---
name: rnm-refine
description: Execute the closed-loop SPICE-vs-RNM refinement cycle using rnm-flow validate, diagnose metric violations and waveform discrepancies, and iteratively tune the SV-RNM model until all acceptance checks pass.
---

# Skill: Closed-Loop RNM Refinement

Use this skill as **Stage 4** of the RNM generation flow.

## Goal
Iteratively refine the SV-RNM behavioral model until every test case and acceptance metric passes against the SPICE golden waveforms.

## Refinement Loop

Repeat the following cycle until `rnm-flow validate` exits with code `0`:

1. **Run validation (reusing cached SPICE goldens for fast iteration):**
   ```bash
   PYTHONPATH=src python3 -m rnm_flow validate <path/to/flow.yaml> --plot
   ```
2. **Inspect the structured report** (`work/reports/validation_report.json`):
   - Check `"passed"` at the top level and per test case.
   - For every failing check, read:
     - `metrics` (e.g., `ref_freq_hz`, `dut_freq_hz`, `freq_err_pct`, `rmse`, `duty_err_pct`, `startup_err_s`)
     - `violations` (exact tolerance breaches)
     - `hints` (automated diagnostic suggestions)
3. **Diagnose root cause by error signature:**
   - **Frequency offset at specific `Vctrl` points**: Refine the PWL breakpoints or polynomial coefficients in `f_vco(vctrl)`.
   - **Frequency error only during transients / steps**: Add control-node RC low-pass filtering (`tau_ctrl`) or reduce internal integration timestep `DT_INT`.
   - **Duty cycle error**: Adjust the phase threshold (`DUTY_CYCLE`) or asymmetric rise/fall shaping.
   - **Startup time mismatch**: Adjust `T_STARTUP` or initial phase bias upon `en` rising edge.
   - **Waveform RMSE / DC offset**: Check `vdd` rail scaling, idle/disabled voltage level, or finite edge transition time.
   - **Cutoff / disabled oscillation leak**: Tighten the `en` gating or `VCTRL_CUTOFF` threshold.
4. **Edit the SV-RNM model** (never relax `flow.yaml` tolerances) and immediately re-run Step 1.
5. **Track iteration progress**: Keep track of the worst-case error across iterations so changes monotonically improve accuracy without regressing previously passing test cases.

## Exit Criteria
- `rnm-flow validate <path/to/flow.yaml> --plot` returns exit code `0` (`"passed": true`) across **all** test cases.
