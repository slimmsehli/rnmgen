# Architecture & Portability Guide

`agentic-rnm-flow` is structured in **four decoupled layers** so that an AMS verification team can swap **any** layer independently — LLM/agent harness, analog simulator, digital/SV-RNM simulator, or target analog IP block.

```mermaid
flowchart TD
    A["Layer 1: Any Coding Agent / LLM\n(Antigravity, Claude Code, Codex, Cursor, Gemini CLI, or custom loop)"] --> B["Layer 2: Portable Agent Skills\n(skills/rnm-intake, spice-golden, rnm-draft, rnm-refine, rnm-signoff)"]
    B --> C["Layer 3: Deterministic Verification CLI\n(rnm-flow: spec parser, waveform engine, comparator, SVG plots)"]
    C --> D1["Layer 4a: AnalogSimulator Adapter\n(built-in: ngspice | custom plugin via module:Class)"]
    C --> D2["Layer 4b: DigitalSimulator Adapter\n(built-in: Verilator | custom plugin via module:Class)"]
    D1 --> E["Canonical CSV Waveforms\n(work/spice/*.csv)"]
    D2 --> F["Canonical CSV Waveforms\n(work/rnm/*.csv)"]
    E --> C
    F --> C
    C --> G["Structured JSON Report + Hints + SVG Plots\n(drives closed-loop refinement)"]
    G -.-> A
```

## 1. Portability Across LLMs and Agents

- The workflow logic lives in plain-Markdown **Agent Skills** (`skills/<name>/SKILL.md`) plus a root `AGENTS.md`, with **zero vendor-specific SDK or prompt-framework lock-in**.
- Every simulator run, waveform extraction, metric computation, and pass/fail decision is executed by the **deterministic Python CLI** (`rnm-flow`), returning structured JSON with machine-readable `metrics`, `violations`, and `hints`.
- Any LLM or coding agent capable of running shell commands and editing files can execute the full closed-loop refinement cycle.

## 2. Portability Across Analog Simulators

All analog backends implement `AnalogSimulator` in `src/rnm_flow/simulators/base.py` and emit canonical CSV (`time,<sig1>,<sig2>,...`) to `work/spice/<test>.csv`.

- Built-in open-source adapter: `ngspice` (`src/rnm_flow/simulators/ngspice.py`)
- External plugin adapter: specify `backend: my_module.path:MyAnalogAdapter` directly in `flow.yaml` (see [`docs/USER_GUIDE.md`](USER_GUIDE.md)).

## 3. Portability Across Digital / SV-RNM Simulators

All digital backends implement `DigitalSimulator` in `src/rnm_flow/simulators/base.py`.

Generated SV-RNM models remain source-portable across simulators through `rnm_common/rnm_macros.svh` and `rnm_common/rnm_pkg.sv`:

| Dialect Flag | Target SV-RNM Dialect | Port Expansion |
|---|---|---|
| `-DRNM_DIALECT_REAL` (default) | Standard SystemVerilog `real` (Verilator, Icarus, open-source SV) | `input real` / `output real` |
| `-DRNM_DIALECT_NETTYPE` | IEEE 1800 SV-RNM `nettype` | `input rnm_pkg::rnm_real_net` |
| `-DRNM_DIALECT_WREAL` | Verilog-AMS / SV-AMS `wreal` | `input wreal` / `output wreal` |

- Built-in open-source adapter: `verilator` (`src/rnm_flow/simulators/verilator.py`)
- External plugin adapter: specify `backend: my_module.path:MyDigitalAdapter` and `dialect: real|nettype|wreal` in `flow.yaml` (see [`docs/USER_GUIDE.md`](USER_GUIDE.md)).

## 4. Dual-Domain AMS Verification Metrics

Point-by-point time-domain RMSE alone is brittle for oscillatory and mixed-signal blocks (a 0.5% frequency delta causes 180° phase drift after 100 cycles and blows up RMSE even for an accurate model).

`rnm_flow.compare` therefore supports **four complementary check modes** per signal and time window (`t_start`..`t_end`):

1. `waveform` — RMSE, MAE, max absolute error, NRMSE %, Pearson correlation (filters, LDOs, amplifiers, DACs).
2. `frequency` — Hysteresis edge extraction, average frequency error %, period error %, duty cycle error %, startup time error, and non-oscillating / cutoff checks (VCOs, ring oscillators, PLLs, charge pumps).
3. `steady_state` — Mean DC level error and peak-to-peak quietness check (disabled/idle states, biasing, bandgap references).
4. `digital` — Thresholded logic-level comparison mismatch % (comparators, SAR ADC outputs, clock/lock flags).
