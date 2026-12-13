"""Configuration models and YAML loader for agentic-rnm-flow."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml


@dataclass
class SimulatorConfig:
    backend: str
    executable: Optional[str] = None
    extra_args: List[str] = field(default_factory=list)
    dialect: str = "real"  # real | nettype | wreal
    include_dirs: List[str] = field(default_factory=list)


@dataclass
class MetricTolerance:
    signal: str
    mode: str = "waveform"  # waveform | frequency | digital | steady_state
    max_rmse: Optional[float] = None
    max_abs_err: Optional[float] = None
    max_nrmse_pct: Optional[float] = None
    min_correlation: Optional[float] = None
    max_freq_err_pct: Optional[float] = None
    max_duty_err_pct: Optional[float] = None
    max_startup_err_s: Optional[float] = None
    threshold_hi: float = 1.0
    threshold_lo: float = 0.8
    t_start: Optional[float] = None
    t_end: Optional[float] = None
    expect_oscillating: Optional[bool] = None
    max_digital_mismatch_pct: Optional[float] = None


@dataclass
class TestCaseConfig:
    name: str
    description: str = ""
    spice_tb: str = ""
    rnm_tb: str = ""
    signals: List[str] = field(default_factory=list)
    t_stop: Optional[float] = None
    dt: Optional[float] = None
    checks: List[MetricTolerance] = field(default_factory=list)
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FlowConfig:
    block_name: str
    root_dir: Path
    work_dir: Path
    spec_path: Optional[Path]
    spice_netlist: Path
    rnm_model: Path
    rnm_common_dir: Path
    analog_sim: SimulatorConfig
    digital_sim: SimulatorConfig
    tests: List[TestCaseConfig] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def resolve(self, rel_or_abs: str | Path) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.root_dir / p).resolve()

    def get_test(self, name: str) -> TestCaseConfig:
        for tc in self.tests:
            if tc.name == name:
                return tc
        raise KeyError(f"Unknown test case '{name}'. Available: {[t.name for t in self.tests]}")


def load_flow_config(config_path: str | Path) -> FlowConfig:
    """Load a flow.yaml configuration file."""
    cfg_file = Path(config_path).resolve()
    root_dir = cfg_file.parent
    raw = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}

    def _res(val: Optional[str], default: Optional[Path] = None) -> Optional[Path]:
        if val is None:
            return default
        p = Path(val)
        return p if p.is_absolute() else (root_dir / p).resolve()

    analog_raw = raw.get("analog_simulator", {"backend": "ngspice"})
    digital_raw = raw.get("digital_simulator", {"backend": "verilator"})

    analog_sim = SimulatorConfig(
        backend=analog_raw.get("backend", "ngspice"),
        executable=analog_raw.get("executable"),
        extra_args=list(analog_raw.get("extra_args", [])),
    )
    digital_sim = SimulatorConfig(
        backend=digital_raw.get("backend", "verilator"),
        executable=digital_raw.get("executable"),
        extra_args=list(digital_raw.get("extra_args", [])),
        dialect=digital_raw.get("dialect", "real"),
        include_dirs=list(digital_raw.get("include_dirs", [])),
    )

    tests: List[TestCaseConfig] = []
    for t in raw.get("tests", []):
        checks: List[MetricTolerance] = []
        for c in t.get("checks", []):
            checks.append(
                MetricTolerance(
                    signal=c["signal"],
                    mode=c.get("mode", "waveform"),
                    max_rmse=c.get("max_rmse"),
                    max_abs_err=c.get("max_abs_err"),
                    max_nrmse_pct=c.get("max_nrmse_pct"),
                    min_correlation=c.get("min_correlation"),
                    max_freq_err_pct=c.get("max_freq_err_pct"),
                    max_duty_err_pct=c.get("max_duty_err_pct"),
                    max_startup_err_s=c.get("max_startup_err_s"),
                    threshold_hi=float(c.get("threshold_hi", 1.0)),
                    threshold_lo=float(c.get("threshold_lo", 0.8)),
                    t_start=c.get("t_start"),
                    t_end=c.get("t_end"),
                    expect_oscillating=c.get("expect_oscillating"),
                    max_digital_mismatch_pct=c.get("max_digital_mismatch_pct"),
                )
            )
        tests.append(
            TestCaseConfig(
                name=t["name"],
                description=t.get("description", ""),
                spice_tb=t.get("spice_tb", ""),
                rnm_tb=t.get("rnm_tb", ""),
                signals=list(t.get("signals", [])),
                t_stop=t.get("t_stop"),
                dt=t.get("dt"),
                checks=checks,
                params=dict(t.get("params", {})),
            )
        )

    # Default rnm_common_dir: look relative to repo root if not specified
    repo_guess = root_dir
    for candidate in [root_dir / "rnm_common", root_dir.parent / "rnm_common", root_dir.parent.parent / "rnm_common"]:
        if candidate.is_dir():
            repo_guess = candidate
            break

    return FlowConfig(
        block_name=raw["block_name"],
        root_dir=root_dir,
        work_dir=_res(raw.get("work_dir"), root_dir / "work"),  # type: ignore[arg-type]
        spec_path=_res(raw.get("spec")),
        spice_netlist=_res(raw["spice_netlist"]),  # type: ignore[arg-type]
        rnm_model=_res(raw["rnm_model"]),  # type: ignore[arg-type]
        rnm_common_dir=_res(raw.get("rnm_common_dir"), repo_guess),  # type: ignore[arg-type]
        analog_sim=analog_sim,
        digital_sim=digital_sim,
        tests=tests,
        metadata=dict(raw.get("metadata", {})),
    )
