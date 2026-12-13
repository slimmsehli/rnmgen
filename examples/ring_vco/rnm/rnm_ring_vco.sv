// -----------------------------------------------------------------------------
// rnm_ring_vco.sv — Portable SystemVerilog Real Number Model (SV-RNM)
// -----------------------------------------------------------------------------
// Models the 5-stage current-starved CMOS Ring Oscillator VCO (`ring_vco.sp`).
//
// Features:
//   - Dialect-portable analog ports via `rnm_macros.svh` (`real` in Verilator;
//     maps cleanly to IEEE 1800 `nettype` or `wreal` via compile-time defines)
//   - Internal RC low-pass filter on control bias node (tau_ctrl = 0.4 ns)
//   - Nonlinear piecewise-linear f(Vctrl) tuning curve matching transistor-level
//     current-starved CMOS saturation physics (characterized from ngspice)
//   - Phase-continuous integration for glitch-free Vctrl frequency steps
//   - Sub-threshold cutoff dead-zone (Vctrl <= VCTRL_CUTOFF) and clean enable gating
//   - Supply-scaled rail-to-rail output (vout in [vss, vdd]) with finite slew
// -----------------------------------------------------------------------------

`timescale 1ps / 1ps

`include "rnm_macros.svh"

module rnm_ring_vco
  import rnm_pkg::*;
#(
  parameter real DT_PS         = 50.0,     // Internal integration step (50 ps)
  parameter real VDD_NOM       = 1.8,      // Nominal supply voltage (V)
  parameter real VTH_EN_HI     = 0.95,     // Enable rising threshold (V)
  parameter real VTH_EN_LO     = 0.85,     // Enable falling threshold (V)
  parameter real VCTRL_CUTOFF  = 0.46,     // MOSFET threshold dead-zone cutoff (V)
  parameter real TAU_CTRL_S    = 0.40e-9,  // Internal control bias RC pole (s)
  parameter real TAU_OUT_S     = 0.18e-9,  // Output buffer finite edge RC pole (s)
  parameter real DUTY_CYCLE    = 0.493     // Output duty cycle fraction
) (
  `RNM_REAL_IN(vctrl),
  `RNM_REAL_IN(en),
  `RNM_REAL_OUT(vout),
  `RNM_REAL_IN(vdd),
  `RNM_REAL_IN(vss)
);

  // Piecewise-linear (PWL) tuning curve f(Vctrl_filt) at VDD = 1.8V.
  // Breakpoints capture the square-law rise near Vth and compression into
  // velocity/bias saturation at higher Vctrl.
  function automatic real eval_vco_freq_hz(input real vc, input real v_sup);
    real f_nom;
    real sup_scale;

    if (vc <= VCTRL_CUTOFF || v_sup <= 0.6) begin
      return 0.0;
    end

    if (vc < 0.70) begin
      f_nom = lerp(vc, VCTRL_CUTOFF, 0.0, 0.70, 35.48e6);
    end else if (vc < 1.00) begin
      f_nom = lerp(vc, 0.70, 35.48e6, 1.00, 117.10e6);
    end else if (vc < 1.30) begin
      // Smooth mid-region knee around 1.15V-1.30V
      if (vc < 1.15)
        f_nom = lerp(vc, 1.00, 117.10e6, 1.15, 139.20e6);
      else
        f_nom = lerp(vc, 1.15, 139.20e6, 1.30, 154.20e6);
    end else if (vc < 1.60) begin
      f_nom = lerp(vc, 1.30, 154.20e6, 1.60, 170.96e6);
    end else begin
      // Gentle saturation slope above 1.6V
      f_nom = 170.96e6 + (vc - 1.60) * 35.0e6;
    end

    // First-order supply sensitivity scaling around nominal VDD
    sup_scale = clamp_real(v_sup / VDD_NOM, 0.0, 1.5);
    return (f_nom > 0.0) ? (f_nom * sup_scale) : 0.0;
  endfunction

  // Internal continuous-time behavioral state
  real  vctrl_filt = 0.0;
  real  phase      = 0.0;   // Normalized phase in [0.0, 1.0)
  real  vout_state = 0.0;
  logic en_active  = 1'b0;

  assign vout = vout_state;

  // Discrete-time integration loop (Verilator --timing compatible)
  initial begin : rnm_integrator
    real dt_s;
    real alpha_ctrl;
    real alpha_out;
    real v_sup;
    real f_inst;
    real v_target;

    dt_s       = DT_PS * 1.0e-12;
    alpha_ctrl = 1.0 - $exp(-dt_s / TAU_CTRL_S);
    alpha_out  = 1.0 - $exp(-dt_s / TAU_OUT_S);

    vctrl_filt = vctrl;
    vout_state = vss;
    phase      = 0.0;
    en_active  = 1'b0;

    forever begin
      #(DT_PS);

      v_sup     = vdd - vss;
      en_active = schmitt_eval(en - vss, VTH_EN_HI, VTH_EN_LO, en_active);

      // RC-filtered internal bias voltage
      vctrl_filt = vctrl_filt + alpha_ctrl * ((vctrl - vss) - vctrl_filt);

      if (en_active && (vctrl_filt > VCTRL_CUTOFF) && (v_sup > 0.6)) begin
        f_inst = eval_vco_freq_hz(vctrl_filt, v_sup);
        phase  = phase + f_inst * dt_s;
        while (phase >= 1.0) begin
          phase = phase - 1.0;
        end
        v_target = (phase < DUTY_CYCLE) ? vdd : vss;
      end else begin
        // Deterministic disabled/cutoff reset
        phase    = 0.0;
        v_target = vss;
      end

      // Finite output buffer slew via first-order exponential filter
      vout_state = vout_state + alpha_out * (v_target - vout_state);
    end
  end

endmodule : rnm_ring_vco
