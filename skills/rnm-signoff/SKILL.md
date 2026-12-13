---
name: rnm-signoff
description: Perform final clean SPICE-vs-RNM regression, portability checks, and generate an engineering signoff report with accuracy metrics and visual waveform comparison plots.
---

# Skill: RNM Verification Signoff

Use this skill as **Stage 5** (final stage) of the RNM generation flow.

## Goal
Confirm reproducibility from scratch and deliver a concise, auditable AMS verification signoff summary.

## Steps

1. **Run a clean end-to-end validation (forcing fresh SPICE + RNM runs + SVG plots):**
   ```bash
   PYTHONPATH=src python3 -m rnm_flow validate <path/to/flow.yaml> --force-spice --plot
   ```
2. **Verify zero lint/compile warnings:**
   - Check `work/rnm/<case>/verilator.log` for any `%Warning-` messages.
3. **Verify portability readiness:**
   - Confirm the RNM model uses `rnm_common/rnm_macros.svh` and `rnm_common/rnm_pkg.sv`.
   - Confirm no testbench-specific hardcoding exists in the model.
4. **Emit the Signoff Summary:**
   - List block name, analog simulator backend, digital simulator backend, and SV-RNM dialect.
   - Present a compact table of every test case, key SPICE vs RNM metrics (e.g., frequency error %, duty cycle error %, steady-state error, RMSE), and PASS/FAIL status.
   - Link to the generated JSON report (`work/reports/validation_report.json`) and SVG comparison plots (`work/reports/*_compare.svg`).
