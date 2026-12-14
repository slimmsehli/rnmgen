# AGENTS.md — Universal Agent Instructions for `agentic-rnm-flow`

This repository implements a **portable, tool-agnostic agentic pipeline** for generating and validating **Real Number Models (RNM)** from an analog specification (PDF/Markdown) and a reference SPICE circuit netlist.

Any coding agent (Antigravity, Claude Code, Codex, Cursor, Gemini CLI, etc.) should follow the modular skills in `skills/` and drive the deterministic simulator/verification CLI (`rnm-flow` / `PYTHONPATH=src python3 -m rnm_flow`).

## End-to-End Agentic Workflow

Execute the stages in order, reading the corresponding `SKILL.md` before starting each stage:

1. **Intake (`skills/rnm-intake/SKILL.md`)**
   - If `flow.yaml` does not exist yet, run `rnm-flow init <block_dir>` to auto-generate a starter `flow.yaml` from the SPICE netlist and spec, then tweak any missing windows/checks.
   - Run `rnm-flow inspect <flow.yaml>` to parse the specification and SPICE subcircuit/ports/parameters.
   - Produce a pin map, operating modes, and acceptance tolerances.
2. **SPICE Golden Characterization (`skills/spice-golden/SKILL.md`)**
   - Run `rnm-flow run-spice <flow.yaml>` to execute the configured analog simulator (`ngspice` by default) and generate golden CSV waveforms under `work/spice/`.
   - Extract physical characteristics (e.g., transfer curves, tuning curves, startup times, steady-state levels) directly from the golden waveforms.
3. **SV-RNM Drafting (`skills/rnm-draft/SKILL.md`)**
   - Author the portable SystemVerilog RNM model using `rnm_common/rnm_macros.svh` and `rnm_common/rnm_pkg.sv`.
   - Ensure the model compiles cleanly with `verilator --binary --timing -Wall` and remains portable to `RNM_DIALECT_NETTYPE` / `RNM_DIALECT_WREAL`.
4. **Closed-Loop Refinement (`skills/rnm-refine/SKILL.md`)**
   - Run `rnm-flow validate <flow.yaml> --plot`.
   - Inspect `work/reports/validation_report.json` (metrics, violations, and automated hints).
   - Refine RNM equations/parameters and re-run `rnm-flow validate <flow.yaml> --plot` until **all tests pass** (exit code `0`).
5. **Signoff (`skills/rnm-signoff/SKILL.md`)**
   - Run a clean verification pass (`rnm-flow validate <flow.yaml> --force-spice --plot`), verify zero warnings, and summarize final SPICE-vs-RNM accuracy metrics and plot paths.

## CLI Invocation

If the package is installed (`pip install -e .`), invoke `rnm-flow`. Otherwise run directly from the repo root:

```bash
PYTHONPATH=src python3 -m rnm_flow <subcommand> ...
```

Key subcommands:
- `list-simulators` — check registered analog/digital adapters and local availability
- `init <block_dir> [--spice FILE] [--spec FILE]` — auto-generate a starter `flow.yaml` from SPICE + spec
- `inspect <flow.yaml>` — parse spec + SPICE netlist
- `run-spice <flow.yaml> [--case NAME]` — run analog reference simulation
- `run-rnm <flow.yaml> [--case NAME]` — compile & run SV-RNM simulation
- `compare <flow.yaml> [--case NAME] [--plot]` — compare waveforms and emit JSON + SVG
- `validate <flow.yaml> [--case NAME] [--force-spice] [--plot]` — full cached SPICE -> RNM -> Compare cycle

## Guardrails

- **Never hardcode testbench stimulus outputs** into an RNM model; the model must compute responses purely from its input ports and internal state.
- **Never relax tolerances in `flow.yaml`** to make a failing model pass; refine the RNM model instead.
- Keep all generated SV-RNM models dialect-portable via `rnm_common/rnm_macros.svh`.
