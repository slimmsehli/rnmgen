---
name: rnm-intake
description: Parse an analog specification (PDF/Markdown) and SPICE circuit netlist to extract pin definitions, operating regimes, behavioral requirements, and verification tolerances before modeling.
---

# Skill: RNM Intake (Spec & SPICE Netlist Analysis)

Use this skill as **Stage 1** of the RNM generation flow.

## Goal
Build a complete, verified contract between the analog specification, the SPICE reference netlist, and the planned SystemVerilog RNM module interface.

## Steps

1. **Auto-generate a starter `flow.yaml` if one does not already exist:**
   ```bash
   PYTHONPATH=src python3 -m rnm_flow init <path/to/block_dir>
   # Or specify paths explicitly:
   PYTHONPATH=src python3 -m rnm_flow init --spice <netlist.sp> --spec <spec.pdf|md> --out <flow.yaml>
   ```
   Review the auto-generated `flow.yaml` (subcircuit ports, detected archetype, starter tests, and extracted tolerances) and refine any missing test windows or spec-specific checks.
2. **Inspect the project configuration, spec, and SPICE netlist:**
   ```bash
   PYTHONPATH=src python3 -m rnm_flow inspect <path/to/flow.yaml>
   ```
3. **Verify simulator availability:**
   ```bash
   PYTHONPATH=src python3 -m rnm_flow list-simulators
   ```
4. **Extract the modeling contract from the `inspect` JSON output:**
   - **Pin & Domain Mapping**: For each SPICE `.subckt` port, classify it as:
     - Analog input (`RNM_REAL_IN`) — e.g., `vctrl`, `vdd`, `vin`, `vref`
     - Analog output (`RNM_REAL_OUT`) — e.g., `vout`, `v_dac`
     - Digital input/output (`input logic` / `output logic`) — e.g., `en`, `clk`, `clk_out`, `dout`
     - Power/ground reference (`vdd`, `vss`)
   - **Operating Regimes**: Normal operating range, cutoff/dead-zone, enable/disable behavior, supply range, and saturation limits.
   - **Key Performance Metrics**: Identify which metrics govern signoff (e.g., frequency vs `vctrl`, RMSE, settling time, duty cycle, code accuracy) and map each metric to a test case in `flow.yaml`.
4. **Check for spec vs netlist discrepancies**:
   - Confirm subcircuit name, port order, and units match the SPICE testbenches.
   - If the user provided only a spec or only a netlist, note any missing parameters that must be characterized in Stage 2 (`spice-golden`).

## Exit Criteria
- Clear pin table with SV-RNM port directions and types.
- Clear list of behavioral regimes and test cases to run in Stage 2.
