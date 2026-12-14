# Application Note: Agentic SV-RNM Generation for a Programmable 3-Bit LDO

**Document ID:** AN-001  
**Target Block:** `ldo` (0–5 V input, 0–3.3 V 3-bit programmable output, 10 mA max load)  
**Toolchain:** `ngspice` (analog golden) + `Verilator 5.x` (digital SV-RNM) + `agentic-rnm-flow`  
**Workflow:** Step-by-step execution of the 5 portable Agent Skills in `skills/`

---

## Scenario & Objective

An analog designer has completed a programmable 3-bit Low-Dropout (LDO) voltage regulator and delivered two artifacts to the Digital/AMS verification team:

1. **Analog Specification**: [`examples/ldo/spec/ldo_spec.md`](../examples/ldo/spec/ldo_spec.md)
2. **SPICE Reference Netlist**: [`examples/ldo/spice/ldo.sp`](../examples/ldo/spice/ldo.sp)

Full-chip mixed-signal regression is too slow at transistor-level SPICE. The AMS engineer uses an AI coding agent driven by `agentic-rnm-flow` to automatically generate, verify, and refine a **fast, dialect-portable SystemVerilog Real Number Model (`rnm_ldo.sv`)** that matches the SPICE netlist across all operating regimes.

### End-to-End Stages Tracked in This Application Note

- [x] **Stage 1 — Intake (`skills/rnm-intake`)**: Parse spec & SPICE netlist, define pin/domain contract and test plan (`flow.yaml`).
- [ ] **Stage 2 — SPICE Golden Characterization (`skills/spice-golden`)**: Author SPICE testbenches, run `ngspice`, extract physical LDO metrics.
- [ ] **Stage 3 — SV-RNM Drafting (`skills/rnm-draft`)**: Draft portable `rnm_ldo.sv` and matching Verilator testbenches.
- [ ] **Stage 4 — Closed-Loop Refinement (`skills/rnm-refine`)**: Iterate `rnm-flow validate --plot` using JSON violations & hints until all checks pass.
- [ ] **Stage 5 — Signoff (`skills/rnm-signoff`)**: Clean regression (`--force-spice --plot`), zero-warning check, and final accuracy summary.

---

## Stage 1: Intake (`skills/rnm-intake`)

### 1.1 Starting Prompt to the Agent

> *"Using `AGENTS.md` and `skills/rnm-intake/SKILL.md`, bootstrap `examples/ldo/flow.yaml` automatically from the analog handoff package (`spec/ldo_spec.md` and `spice/ldo.sp`) using `rnm-flow init`, refine any missing checks against Section 6 of the spec, and produce the SV-RNM interface and verification contract."*

### 1.2 Auto-Generating `flow.yaml` & Running Intake

Rather than hand-authoring `flow.yaml` from scratch, the agent runs `rnm-flow init` directly on the analog handoff directory, followed by `list-simulators` and `inspect`:

```bash
PYTHONPATH=src python3 -m rnm_flow init examples/ldo
PYTHONPATH=src python3 -m rnm_flow list-simulators
PYTHONPATH=src python3 -m rnm_flow inspect examples/ldo/flow.yaml
```

**What `rnm-flow init` extracted automatically from `spice/ldo.sp` + `spec/ldo_spec.md`:**
- **Subcircuit & Block Name**: `ldo` (`.subckt ldo vin en vsel2 vsel1 vsel0 vout vss`, 23 devices)
- **Port Classification**:
  - `inputs`: `["vin"]` | `enables`: `["en"]` | `selects`: `["vsel2", "vsel1", "vsel0"]` | `outputs`: `["vout"]` | `grounds`: `["vss"]`
- **Detected Archetype**: `regulator`
- **Extracted Spec Tolerances**: `max_ss_err = 15 mV`, `max_rmse = 35 mV`, `Vth = 0.9 V`
- **Auto-Generated Starter Test Suites**: `vsel_sweep`, `enable_startup`, `line_dropout`, `load_step`

The user (or agent) then reviews the generated [`examples/ldo/flow.yaml`](../examples/ldo/flow.yaml) and only needs to tweak any extra windows (such as per-code steady-state windows on `vsel_sweep` or post-shutdown checks) rather than writing boilerplate YAML from scratch.

**Observed `list-simulators` & `inspect` summary:**
- **Available Simulators**: `ngspice` (`available: true`), `verilator` (`available: true`).
- **Parsed Specification**: `examples/ldo/spec/ldo_spec.md` (`4866` chars extracted).
- **Target RNM Status**: `rnm_model_exists: false` (expected prior to Stage 3).

### 1.3 Extracted Pin & Domain Mapping Contract

| SPICE Pin | Direction | Electrical Domain | SV-RNM Port Declaration | Notes |
|---|---|---|---|---|
| `vin` | Input | Analog (`0.0–5.0 V`) | `` `RNM_REAL_IN(vin) `` | Unregulated supply; UVLO releases above `~0.85 V` |
| `en` | Input | Digital/Analog (`0/1.8 V`) | `` `RNM_REAL_IN(en) `` | Active-high enable; Schmitt threshold around `0.90 V` |
| `vsel2` | Input | Digital/Analog (`0/1.8 V`) | `` `RNM_REAL_IN(vsel2) `` | Voltage select MSB (`Vth = 0.90 V`) |
| `vsel1` | Input | Digital/Analog (`0/1.8 V`) | `` `RNM_REAL_IN(vsel1) `` | Voltage select bit 1 (`Vth = 0.90 V`) |
| `vsel0` | Input | Digital/Analog (`0/1.8 V`) | `` `RNM_REAL_IN(vsel0) `` | Voltage select LSB (`Vth = 0.90 V`) |
| `vout` | Output | Analog (`0.0–3.3 V`) | `` `RNM_REAL_OUT(vout) `` | Regulated output (`0.0–3.3 V`, rated `<= 10 mA`) |
| `vss` | Input | Ground (`0.0 V`) | `` `RNM_REAL_IN(vss) `` | Reference ground |
| `iload` *(RNM load hook)* | Input | Analog Current (`A`) | `` `RNM_REAL_IN(iload) `` | Explicit load current input for directional SV-RNM (see note below) |

> **AMS Modeling Note — Handling Load Current in Directional SV-RNM:**  
> In SPICE, load current `Iload` is solved implicitly via Kirchhoff's Current Law (KCL) on node `vout`. Under Verilator's directional `real` dialect (`-DRNM_DIALECT_REAL`), there is no bidirectional Thevenin/Norton net resolution. Adding an explicit `` `RNM_REAL_IN(iload) `` port allows the RNM to physically model **dropout IR drop (`Vout = Vin - Iload * Rpass`)**, **load regulation**, **transient load-step droop**, and **over-current limiting (`> 11.5 mA`)** cleanly in digital simulation. (For resistive loads, the testbench feeds `iload = vout / Rload`; for current-sink loads, it drives `iload` directly.)

### 1.4 Operating Regimes & Test Plan (`examples/ldo/flow.yaml`)

| Test Case | Regimes Covered | Acceptance Checks |
|---|---|---|
| `vsel_sweep` | All 8 codes (`000`–`111`: `1.2 V` to `3.3 V`) at `Vin = 4.5 V`, `Iload = 5 mA` | 8 steady-state checks (`<= 15 mV` each) + full waveform (`RMSE <= 35 mV`, `r >= 0.995`) |
| `enable_startup` | Pre-enable off, soft-start ramp (`τ ≈ 5 µs`), `3.3 V @ 10 mA`, active shutdown discharge | Pre/post-off `<= 20 mV`, steady-state `<= 15 mV`, waveform `RMSE <= 35 mV`, `r >= 0.99` |
| `line_dropout` | `Vin` sweep `0 V -> 5.0 V` at `3.3 V` target, `Rload = 330 Ω` (UVLO -> dropout -> regulation) | UVLO `<= 20 mV`, regulated `<= 15 mV`, full sweep `RMSE <= 40 mV`, `r >= 0.99` |
| `load_step` | Load transient `0.1 mA -> 10 mA -> 0.1 mA` at `1.8 V`, `Vin = 4.5 V` | Light & heavy steady-state `<= 15 mV`, transient waveform `RMSE <= 30 mV` |

### 1.5 Stage 1 Exit Criteria
- [x] `ngspice` and `verilator` confirmed available.
- [x] Spec & SPICE netlist parsed with zero pin/subcircuit discrepancies.
- [x] `flow.yaml` verification contract established across all operating regimes.

---

*(Stages 2–5 will be appended as we execute each stage step by step.)*
