# agentic-rnm-flow

A **portable, open-source agentic pipeline** for generating and validating **SystemVerilog Real Number Models (SV-RNM)** from an analog specification (PDF/Markdown) and a reference SPICE circuit netlist.

Built for **Digital & Mixed-Signal (AMS) simulation and verification engineers**, this repository separates **agent intelligence** (portable Markdown Skills) from **deterministic simulation and waveform verification** (pluggable simulator adapters + dual-domain AMS comparator).

- **100% open-source reference stack**: Runs end-to-end out of the box with **ngspice** (transistor-level SPICE reference) and **Verilator 5.x** (digital SV-RNM simulation).
- **Portable across LLMs & coding agents**: Skills-first architecture (`AGENTS.md` + `skills/*/SKILL.md`) works with Antigravity, Claude Code, Codex, Cursor, Gemini CLI, or custom CI agent loops.
- **Portable across simulators**: Pluggable `AnalogSimulator` / `DigitalSimulator` Python interfaces with dynamic `module.path:ClassName` plugin loading in `flow.yaml`, plus a compile-time SV-RNM dialect layer (`rnm_common/rnm_macros.svh`) supporting `real`, IEEE 1800 `nettype`, and `wreal`.

> **Want to plug in your own agent or simulator?** See the step-by-step [**User & Extensibility Guide**](docs/USER_GUIDE.md).

---

## Pipeline Overview

```mermaid
flowchart LR
    A["PDF Spec + SPICE Netlist"] --> B["1. Intake\n(rnm-intake)"]
    B --> C["2. Golden SPICE Sim\n(ngspice / plugin)"]
    C --> D["3. Draft SV-RNM\n(rnm_macros.svh)"]
    D --> E["4. Digital Sim\n(Verilator / plugin)"]
    E --> F["5. AMS Compare\n(Time + Freq + Steady-State)"]
    F -- "FAIL + JSON hints" --> D
    F -- "PASS + SVG plots" --> G["6. Validated RNM Signoff"]
```

---

## Quick Start

### Prerequisites

- Python `>= 3.10` with `numpy` and `PyYAML`
- `ngspice` (open-source analog SPICE reference simulator)
- `verilator` `>= 5.0` (supporting `--binary --timing` and `real` ports)

### 1. Check Available Simulator Backends

```bash
PYTHONPATH=src python3 -m rnm_flow list-simulators
```

### 2. Inspect Spec (PDF) & SPICE Netlist

```bash
PYTHONPATH=src python3 -m rnm_flow inspect examples/ring_vco/flow.yaml
```

### 3. Run End-to-End SPICE vs. SV-RNM Validation (with SVG Plots)

```bash
PYTHONPATH=src python3 -m rnm_flow validate examples/ring_vco/flow.yaml --force-spice --plot
```

Generated artifacts appear under `examples/ring_vco/work/`:
- `spice/*.csv` — Canonical golden analog waveforms from `ngspice`
- `rnm/*.csv` — Canonical digital RNM waveforms from `verilator`
- `reports/validation_report.json` — Machine-readable pass/fail metrics, violations, and refinement hints
- `reports/*_compare.svg` — Overlaid SPICE vs. RNM waveforms and instantaneous frequency plots (zero external plotting dependencies)

### 4. Run Core Unit Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## Reference Benchmark: 5-Stage Current-Starved CMOS Ring Oscillator VCO

`examples/ring_vco/` demonstrates the full pipeline on a **transistor-level 5-stage current-starved CMOS Ring Oscillator VCO** (a classic PLL mixed-signal building block):

- **Specification**: `examples/ring_vco/spec/ring_vco_spec.pdf` (reproducible via `generate_spec_pdf.py`)
- **Reference SPICE Netlist**: `examples/ring_vco/spice/ring_vco.sp` (genuine CMOS MOSFETs with nonlinear current-starved saturation, enable NAND gating, control RC pole, and rail-to-rail output buffer)
- **Generated Portable SV-RNM**: `examples/ring_vco/rnm/rnm_ring_vco.sv` (phase-continuous discrete-time integrator, PWL nonlinear tuning curve, cutoff & enable gating, zero Verilator `-Wall` warnings)

### Verified SPICE (ngspice) vs. SV-RNM (Verilator) Results

| Test Case | Regime / Window | SPICE (`ngspice`) | SV-RNM (`Verilator`) | Error | Status |
|---|---|---|---|---|---|
| `enable_startup` | Disabled (`EN=0V`) | `0.000 V` (quiet) | `0.000 V` (quiet) | `< 1 uV` | PASS |
| `enable_startup` | Active (`Vctrl=1.0V`) | `117.116 MHz` (49.0% duty) | `117.093 MHz` (49.3% duty) | `-0.02%` freq | PASS |
| `vctrl_sweep` | Step 1 (`Vctrl=0.7V`) | `35.479 MHz` | `35.478 MHz` | `-0.002%` freq | PASS |
| `vctrl_sweep` | Step 2 (`Vctrl=1.0V`) | `117.060 MHz` | `117.086 MHz` | `+0.022%` freq | PASS |
| `vctrl_sweep` | Step 3 (`Vctrl=1.3V`) | `154.187 MHz` | `154.217 MHz` | `+0.019%` freq | PASS |
| `vctrl_sweep` | Step 4 (`Vctrl=1.6V`) | `170.958 MHz` | `170.965 MHz` | `+0.004%` freq | PASS |
| `cutoff_behavior` | Sub-threshold (`0.35V`) | No oscillation | No oscillation | `0` edges | PASS |
| `cutoff_behavior` | Turn-on (`1.2V`, unseen) | `145.652 MHz` | `144.204 MHz` | `-0.99%` freq | PASS |

---

## Included Portable Agent Skills (`skills/`)

| Skill | Stage | Responsibility |
|---|---|---|
| `skills/rnm-intake/SKILL.md` | 1. Intake | Parse PDF spec & SPICE subcircuit/ports/models via `rnm-flow inspect` |
| `skills/spice-golden/SKILL.md` | 2. Golden Sim | Run analog simulator, verify convergence, characterize circuit physics |
| `skills/rnm-draft/SKILL.md` | 3. Model Draft | Write dialect-portable SV-RNM (`rnm_macros.svh`) & digital unit testbenches |
| `skills/rnm-refine/SKILL.md` | 4. Refinement | Iterate `rnm-flow validate --plot` using structured metrics & diagnostic hints |
| `skills/rnm-signoff/SKILL.md` | 5. Signoff | Clean regression (`--force-spice`), zero-warning check, and accuracy summary |

---

## Documentation

- [**User & Extensibility Guide**](docs/USER_GUIDE.md) — How to bootstrap a new block (`rnm-flow init`), connect any LLM/coding agent, and plug in custom analog or digital simulators via `module.path:ClassName`.
- [**Application Note: LDO SV-RNM Walkthrough**](docs/APPNOTE_LDO_RNM.md) — Step-by-step walkthrough turning an analog LDO handoff (`ldo_spec.md` + `ldo.sp`) into a validated SV-RNM model.
- [**Architecture & Portability Guide**](docs/ARCHITECTURE.md) — System layers, SV-RNM dialect mapping (`real` / `nettype` / `wreal`), and dual-domain AMS comparison metrics.

---

## Repository Structure

```text
├── AGENTS.md                        # Universal agent instructions
├── pyproject.toml                   # Python packaging & `rnm-flow` CLI entry point
├── rnm_common/
│   ├── rnm_macros.svh               # Portable real / nettype / wreal macros
│   └── rnm_pkg.sv                   # Shared physical types & interpolation helpers
├── skills/                          # Portable SKILL.md workflow stages
│   ├── rnm-intake/SKILL.md
│   ├── spice-golden/SKILL.md
│   ├── rnm-draft/SKILL.md
│   ├── rnm-refine/SKILL.md
│   └── rnm-signoff/SKILL.md
├── src/rnm_flow/
│   ├── cli.py                       # Unified CLI (init, inspect, run-spice, run-rnm, compare, validate)
│   ├── init_flow.py                 # Auto-generates starter flow.yaml from SPICE + spec
│   ├── config.py                    # flow.yaml loader & dataclasses
│   ├── spec_parser.py               # PDF/text spec & SPICE netlist parser
│   ├── waveform.py                  # Canonical waveforms, wrdata/CSV I/O, edge/freq analysis
│   ├── compare.py                   # Dual-domain comparator (waveform, frequency, steady_state, digital)
│   ├── plot.py                      # Zero-dependency SVG SPICE-vs-RNM waveform plotter
│   └── simulators/
│       ├── base.py                  # AnalogSimulator / DigitalSimulator interfaces & plugin loader
│       ├── ngspice.py               # Open-source ngspice adapter
│       └── verilator.py             # Open-source Verilator 5.x adapter
├── examples/ring_vco/               # End-to-end transistor-level CMOS Ring VCO demo
│   ├── flow.yaml
│   ├── spec/ring_vco_spec.pdf
│   ├── spice/                       # Transistor-level netlist & ngspice testbenches
│   ├── rnm/rnm_ring_vco.sv          # Validated portable SV-RNM model
│   └── tb/                          # Verilator SV-RNM testbenches
├── docs/
│   ├── USER_GUIDE.md                # Step-by-step usage & agent/simulator plugin guide
│   └── ARCHITECTURE.md              # Architecture & dialect portability guide
└── tests/test_rnm_flow.py           # Core Python unit tests
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
