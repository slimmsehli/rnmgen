# User & Extensibility Guide

This guide explains how to:
1. Run `agentic-rnm-flow` on your own analog IP block (PDF/Markdown spec + SPICE netlist).
2. Plug in **any main LLM or coding agent** to automate RNM drafting and closed-loop refinement.
3. Plug in **your own analog or digital simulator** without modifying the core repository.

---

## 1. Running the Flow on a New Analog Block

### Step 1 — Create a Block Directory

Create a folder (e.g., `examples/my_block/`) with your inputs:

```text
examples/my_block/
├── flow.yaml              # Declarative block, simulator, and test config
├── spec/
│   └── my_block_spec.pdf  # PDF, Markdown (.md), or plain-text (.txt) specification
├── spice/
│   ├── my_block.sp        # Reference SPICE subcircuit netlist
│   └── tb_case1.sp        # SPICE testbench deck(s) using {{NETLIST_PATH}} & {{OUTPUT_RAW}}
├── rnm/
│   └── rnm_my_block.sv    # Target SV-RNM file (created/refined by the agent)
└── tb/
    └── tb_case1.sv        # Matching digital SV testbench accepting +OUT_CSV=<path>
```

### Step 2 — Auto-Generate `flow.yaml` (and Tweak If Needed)

Instead of writing `flow.yaml` by hand from scratch, run `rnm-flow init` on your block directory (or pass `--spice` and `--spec` explicitly):

```bash
PYTHONPATH=src python3 -m rnm_flow init examples/my_block
# Or explicitly:
# PYTHONPATH=src python3 -m rnm_flow init --spice path/to/my_block.sp --spec path/to/spec.md --out examples/my_block/flow.yaml
```

`rnm-flow init` automatically parses your SPICE `.subckt` ports, classifies inputs/enables/select buses/outputs/grounds, inspects the spec for block archetype (`regulator`, `oscillator`, `mixed_digital`, `generic_analog`) and tolerance hints, and writes a commented starter `flow.yaml` ready for you (or your agent) to review and tweak:

```yaml
block_name: my_block

spec: spec/my_block_spec.pdf
spice_netlist: spice/my_block.sp
rnm_model: rnm/rnm_my_block.sv
rnm_common_dir: ../../rnm_common
work_dir: work

analog_simulator:
  backend: ngspice         # Built-in default, or 'module.path:ClassName'

digital_simulator:
  backend: verilator       # Built-in default, or 'module.path:ClassName'
  dialect: real            # real | nettype | wreal

tests:
  - name: step_response
    description: "Transient step response"
    spice_tb: spice/tb_case1.sp
    rnm_tb: tb/tb_case1.sv
    signals: [vin, vout]
    t_stop: 500.0e-9
    dt: 0.5e-9
    checks:
      - signal: vout
        mode: waveform     # waveform | frequency | steady_state | digital
        t_start: 10.0e-9
        t_end: 500.0e-9
        max_rmse: 0.02
        min_correlation: 0.99
```

### Step 3 — Run the CLI Stages Manually (or Let an Agent Drive Them)

```bash
# 1. Inspect spec + SPICE subcircuit pins & parameters
PYTHONPATH=src python3 -m rnm_flow inspect examples/my_block/flow.yaml

# 2. Run SPICE reference simulation(s) -> work/spice/*.csv
PYTHONPATH=src python3 -m rnm_flow run-spice examples/my_block/flow.yaml

# 3. Compile & simulate the SV-RNM model -> work/rnm/*.csv
PYTHONPATH=src python3 -m rnm_flow run-rnm examples/my_block/flow.yaml

# 4. Compare waveforms and generate JSON report + SVG plots
PYTHONPATH=src python3 -m rnm_flow compare examples/my_block/flow.yaml --plot

# Or run the full cached validation loop in one command:
PYTHONPATH=src python3 -m rnm_flow validate examples/my_block/flow.yaml --plot
```

Exit code is `0` when **all checks pass**, and `1` when any compile, simulation, or tolerance check fails.

---

## 2. Plugging in Your Main Agent / LLM

The pipeline is **agent-agnostic** because all workflow instructions live in plain-Markdown Skills (`skills/*/SKILL.md` + `AGENTS.md`) and all simulation/verification feedback is deterministic JSON emitted by `rnm-flow`.

### Option A — Interactive Coding Agents (Antigravity, Claude Code, Codex, Cursor, Gemini CLI, etc.)

1. Open the repository in your preferred coding agent.
2. Make sure the agent can execute terminal commands (`ngspice`, `verilator`, `python3`).
   - Tools that auto-discover `AGENTS.md` and `skills/*/SKILL.md` will pick up the workflow automatically.
   - For tools with a tool-specific rules file (e.g., `.cursorrules`, `CLAUDE.md`, or system prompt), simply reference `AGENTS.md` and `skills/`.
3. Prompt the agent with your target block:
   > *"Read `AGENTS.md` and follow the 5 skills in `skills/` in order to generate, verify, and refine the SV-RNM model for `examples/my_block/flow.yaml` until `rnm-flow validate --force-spice --plot` exits 0 with zero warnings."*

### Option B — Custom / Headless LLM Agent Loop (CI or Custom Orchestrator)

You can drive the exact same flow from any Python/API LLM harness without changing any skills or simulator code:

```python
import json, subprocess

FLOW = "examples/my_block/flow.yaml"

# 1. Gather spec + SPICE netlist context for your LLM prompt
intake = json.loads(subprocess.check_output(
    ["python3", "-m", "rnm_flow", "inspect", FLOW], text=True
))

# 2. Extract golden SPICE waveforms once
subprocess.run(["python3", "-m", "rnm_flow", "run-spice", FLOW], check=True)

# 3. Closed-loop refinement (max N iterations)
for iteration in range(1, 8):
    # -> Call your LLM with skills/rnm-draft or skills/rnm-refine + intake + last_report
    # -> Write updated SV-RNM code to intake["rnm_model"]

    proc = subprocess.run(
        ["python3", "-m", "rnm_flow", "validate", FLOW, "--plot"],
        capture_output=True,
        text=True,
    )
    report = json.loads(proc.stdout)
    if proc.returncode == 0 and report.get("passed"):
        print(f"RNM validated in {iteration} iteration(s)!")
        break
    # Feed report["tests"][*]["checks"][*]["violations"] and ["hints"] back to the LLM
```

Key design rule: **keep the LLM responsible for modeling decisions**, and let `rnm-flow` remain the deterministic oracle for compilation, simulation, waveform alignment, and pass/fail scoring.

---

## 3. Plugging in Another Analog Simulator

Any SPICE or circuit simulator can be plugged into `agentic-rnm-flow` as long as its adapter implements `AnalogSimulator.run_test()` and writes a **canonical CSV waveform file**:

```csv
time,vctrl,en,vout
0.000000000000e+00,1.000000000e+00,0.000000000e+00,0.000000000e+00
2.500000000000e-10,1.000000000e+00,0.000000000e+00,0.000000000e+00
```

### Step 1 — Implement an `AnalogSimulator` Subclass

Create a Python module anywhere on your `PYTHONPATH` (e.g., `my_adapters/my_spice.py`):

```python
from pathlib import Path
import subprocess, time
from rnm_flow.config import FlowConfig, TestCaseConfig
from rnm_flow.simulators.base import AnalogSimulator, SimResult
from rnm_flow.waveform import WaveformSet

class MyAnalogSimulator(AnalogSimulator):
    name = "my_spice"
    default_executable = "my_spice_cli"

    def run_test(self, flow: FlowConfig, test: TestCaseConfig) -> SimResult:
        out_dir = flow.work_dir / "spice" / test.name
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_out = flow.work_dir / "spice" / f"{test.name}.csv"
        log_path = out_dir / "sim.log"

        tb_path = flow.resolve(test.spice_tb)
        cmd = [self.executable, *self.config.extra_args, str(tb_path)]

        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=str(out_dir), capture_output=True, text=True)
        elapsed = time.perf_counter() - t0
        log_path.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")

        if proc.returncode != 0:
            return SimResult(
                simulator=self.name,
                test_name=test.name,
                success=False,
                returncode=proc.returncode,
                waveform_csv=None,
                log_path=log_path,
                command=cmd,
                elapsed_s=elapsed,
                error_summary=proc.stderr[:400],
            )

        # Convert your simulator's native output into a WaveformSet and save canonical CSV:
        # wf = WaveformSet(time=t_arr, signals={"vout": vout_arr, ...})
        # wf.save_csv(csv_out)
        return SimResult(
            simulator=self.name,
            test_name=test.name,
            success=csv_out.exists(),
            returncode=0,
            waveform_csv=csv_out if csv_out.exists() else None,
            log_path=log_path,
            command=cmd,
            elapsed_s=elapsed,
        )
```

### Step 2 — Select Your Plugin in `flow.yaml`

Use the built-in `module.path:ClassName` plugin syntax — **no edits to `rnm_flow` source code required**:

```yaml
analog_simulator:
  backend: my_adapters.my_spice:MyAnalogSimulator
  executable: /opt/tools/bin/my_spice_cli   # Optional override
  extra_args: ["-threads", "4"]             # Optional extra CLI flags
```

---

## 4. Plugging in Another Digital / SV-RNM Simulator

All generated models use `rnm_common/rnm_macros.svh` and `rnm_common/rnm_pkg.sv`, which map analog real ports cleanly at compile time:

| `flow.yaml` `dialect` | Preprocessor Define | Port Expansion |
|---|---|---|
| `real` (default) | `-DRNM_DIALECT_REAL` | `input real` / `output real` |
| `nettype` | `-DRNM_DIALECT_NETTYPE` | `input rnm_pkg::rnm_real_net` (IEEE 1800 `nettype`) |
| `wreal` | `-DRNM_DIALECT_WREAL` | `input wreal` / `output wreal` |

### Step 1 — Implement a `DigitalSimulator` Subclass

Create a Python module on your `PYTHONPATH` (e.g., `my_adapters/my_sv_sim.py`):

```python
from pathlib import Path
import subprocess, time
from rnm_flow.config import FlowConfig, TestCaseConfig
from rnm_flow.simulators.base import DigitalSimulator, SimResult

DIALECT_FLAGS = {
    "real": "RNM_DIALECT_REAL",
    "nettype": "RNM_DIALECT_NETTYPE",
    "wreal": "RNM_DIALECT_WREAL",
}

class MyDigitalSimulator(DigitalSimulator):
    name = "my_sv_sim"
    default_executable = "my_sv_sim_cli"

    def run_test(self, flow: FlowConfig, test: TestCaseConfig) -> SimResult:
        out_dir = flow.work_dir / "rnm" / test.name
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_out = flow.work_dir / "rnm" / f"{test.name}.csv"
        log_path = out_dir / "sim.log"

        dialect_def = DIALECT_FLAGS.get(self.config.dialect.lower(), "RNM_DIALECT_REAL")
        rnm_pkg = flow.rnm_common_dir / "rnm_pkg.sv"
        tb_src = flow.resolve(test.rnm_tb)

        cmd = [
            self.executable,
            f"+define+{dialect_def}",
            f"+incdir+{flow.rnm_common_dir}",
            str(rnm_pkg),
            str(flow.rnm_model),
            str(tb_src),
            f"+OUT_CSV={csv_out}",
            *[f"+{k}={v}" for k, v in test.params.items()],
            *self.config.extra_args,
        ]

        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=str(out_dir), capture_output=True, text=True)
        elapsed = time.perf_counter() - t0
        log_path.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")

        return SimResult(
            simulator=self.name,
            test_name=test.name,
            success=(proc.returncode == 0 and csv_out.exists()),
            returncode=proc.returncode,
            waveform_csv=csv_out if csv_out.exists() else None,
            log_path=log_path,
            command=cmd,
            elapsed_s=elapsed,
            error_summary="" if proc.returncode == 0 else proc.stderr[:400],
        )
```

### Step 2 — Select Your Plugin and Dialect in `flow.yaml`

```yaml
digital_simulator:
  backend: my_adapters.my_sv_sim:MyDigitalSimulator
  dialect: nettype          # Switch SV-RNM port dialect without editing the .sv model!
  executable: /opt/tools/bin/my_sv_sim_cli
  extra_args: []
```

Because both the analog and digital adapters converge onto the same canonical CSV contract, **all waveform comparison checks, refinement hints, SVG plots, and Agent Skills continue working identically** with zero changes.

---

## 5. Choosing Verification Check Modes in `flow.yaml`

Each test case supports multiple windowed checks (`t_start` to `t_end`):

| Mode | Best For | Key Parameters |
|---|---|---|
| `waveform` | Filters, LDOs, amplifiers, DACs, S&H | `max_rmse`, `max_abs_err`, `max_nrmse_pct`, `min_correlation` |
| `frequency` | VCOs, ring oscillators, PLLs, PWM | `max_freq_err_pct`, `max_duty_err_pct`, `max_startup_err_s`, `expect_oscillating`, `threshold_hi`, `threshold_lo` |
| `steady_state` | Disabled states, biasing, bandgaps | `max_abs_err`, `expect_oscillating` |
| `digital` | Comparators, ADC outputs, lock/ready flags | `max_digital_mismatch_pct`, `threshold_hi`, `threshold_lo` |
