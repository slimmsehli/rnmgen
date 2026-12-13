---
name: rnm-draft
description: Author a portable SystemVerilog Real Number Model (RNM) using rnm_common macros/packages and digital testbenches compatible with Verilator and other SV-RNM simulators.
---

# Skill: Portable SV-RNM Model Drafting

Use this skill as **Stage 3** of the RNM generation flow.

## Goal
Write a clean, physical, fast, and simulator-portable SystemVerilog RNM model that reproduces the analog block's behavior across all operating regimes.

## Portability Rules (Mandatory)

1. **Include the portable RNM header and package:**
   ```systemverilog
   `include "rnm_macros.svh"
   import rnm_pkg::*;
   ```
2. **Use `RNM_REAL_IN(...)` and `RNM_REAL_OUT(...)`** for analog real-valued ports so the exact same RTL compiles under:
   - `RNM_DIALECT_REAL` (Verilator / open-source digital simulators)
   - `RNM_DIALECT_NETTYPE` (IEEE 1800 SV-RNM `nettype` simulators)
   - `RNM_DIALECT_WREAL` (Verilog-AMS / SV-AMS `wreal`)
3. **Avoid non-portable constructs:**
   - Do not use simulator-specific DPI hacks unless isolated in a testbench harness.
   - Keep `verilator --binary --timing -Wall` warning-free (explicit width casts, no unused signals, clean `real` literals).

## Modeling Guidelines

- **Physical & Causal**: Compute outputs solely from inputs (`vctrl`, `vdd`, `en`, etc.) and internal state (e.g., accumulated phase, filtered voltage, startup timer). Never embed test-specific timestamps.
- **Oscillators / VCOs / PLL Blocks**:
  - Use a **continuous phase accumulator** (`phase = phase + f_inst * dt`) so step changes in `vctrl` produce glitch-free, phase-continuous frequency transitions.
  - Model nonlinear tuning curves `f(vctrl)` using piecewise-linear (PWL) interpolation (`rnm_pkg::lerp`) or smooth polynomial fits derived from SPICE golden characterization, plus supply scaling if applicable.
  - Explicitly model enable gating, sub-threshold cutoff (`vctrl < VCTRL_MIN`), startup delay, output voltage rails (`0 .. vdd`), and finite edge rise/fall or duty cycle.
- **Continuous-Time / Filter / Regulator Blocks**:
  - Use discrete-time exponential integration (`y += (y_target - y) * (1 - exp(-dt / tau))`) for unconditional stability across timesteps.
- **Testbench CSV Logging**:
  - Digital testbenches accept `+OUT_CSV=<path>` (plus any `+PARAM=VAL` plusargs from `flow.yaml`) and emit canonical CSV (`time,<signals...>`) matching the SPICE signal names.

## Verification of Draft

Run the digital simulator compile & run check:
```bash
PYTHONPATH=src python3 -m rnm_flow run-rnm <path/to/flow.yaml>
```
Fix any compilation or lint issues reported in `work/rnm/<case>/verilator.log` before entering Stage 4 (`rnm-refine`).
