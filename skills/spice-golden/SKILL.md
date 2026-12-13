---
name: spice-golden
description: Run the configured analog simulator (ngspice by default) on SPICE testbenches, validate analog convergence and waveform sanity, and extract golden reference metrics for RNM modeling.
---

# Skill: SPICE Golden Extraction & Characterization

Use this skill as **Stage 2** of the RNM generation flow.

## Goal
Generate clean, trustworthy golden analog waveforms from the reference SPICE netlist and extract quantitative circuit behavior to guide RNM parameter fitting.

## Steps

1. **Execute all SPICE reference testbenches:**
   ```bash
   PYTHONPATH=src python3 -m rnm_flow run-spice <path/to/flow.yaml>
   ```
   - To run a single test case while debugging:
     ```bash
     PYTHONPATH=src python3 -m rnm_flow run-spice <path/to/flow.yaml> --case <case_name>
     ```
2. **Verify simulation health:**
   - Confirm `"passed": true` in the CLI JSON output.
   - If any test fails, inspect `work/spice/<case_name>/ngspice.log` for convergence issues, missing `.include` paths, or syntax errors.
   - Confirm each generated `work/spice/<case_name>.csv` has monotonic timestamps and expected signal columns.
3. **Characterize the golden circuit behavior:**
   - Use a short Python inspection snippet against `work/spice/<case_name>.csv` (or `rnm_flow.waveform.analyze_oscillation`) to measure:
     - DC / steady-state output levels (disabled, cutoff, active)
     - Static transfer curve (e.g., `f_osc(Vctrl)` at each operating point, or `Vout(Vin, Iload)`)
     - Dynamic metrics (startup delay, slew/rise/fall time, settling time constant, duty cycle)
   - Record these extracted physical parameters — they form the quantitative basis for the initial SV-RNM draft in Stage 3.

## Exit Criteria
- All SPICE test cases pass cleanly and produce canonical CSVs under `work/spice/`.
- Key physical parameters of the reference SPICE circuit are measured and documented.
