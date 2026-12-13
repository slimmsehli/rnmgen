// -----------------------------------------------------------------------------
// rnm_pkg.sv — Shared Types and Utilities for Portable SystemVerilog RNM
// -----------------------------------------------------------------------------
// Provides physical-quantity typedefs, piecewise-linear (PWL) interpolation,
// and optional IEEE 1800 nettype resolution for SV-RNM compliant simulators.
// -----------------------------------------------------------------------------

package rnm_pkg;

  typedef real rnm_voltage_t;
  typedef real rnm_current_t;
  typedef real rnm_freq_t;
  typedef real rnm_time_t;

`ifdef RNM_DIALECT_NETTYPE
  // Single-driver / average-resolved real nettype for IEEE 1800 SV-RNM tools
  function automatic real rnm_avg_resolve(input real drivers[]);
    real acc = 0.0;
    int  n   = drivers.size();
    if (n == 0) return 0.0;
    for (int i = 0; i < n; i++) acc += drivers[i];
    return acc / real'(n);
  endfunction

  nettype real rnm_real_net with rnm_avg_resolve;
`endif

  // Clamp a real value to [lo, hi]
  function automatic real clamp_real(input real x, input real lo, input real hi);
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
  endfunction

  // Linear interpolation between two points
  function automatic real lerp(input real x, input real x0, input real y0, input real x1, input real y1);
    if (x1 == x0) return y0;
    return y0 + (y1 - y0) * ((x - x0) / (x1 - x0));
  endfunction

  // Smooth supply/enable threshold check with hysteresis
  function automatic logic schmitt_eval(
    input real  vin,
    input real  vth_hi,
    input real  vth_lo,
    input logic prev_state
  );
    if (vin >= vth_hi) return 1'b1;
    if (vin <= vth_lo) return 1'b0;
    return prev_state;
  endfunction

endpackage : rnm_pkg
