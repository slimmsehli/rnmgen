"""Automatic starter `flow.yaml` generator from a SPICE netlist and specification."""

from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import yaml

from .spec_parser import SpiceSubckt, extract_spec_text, parse_spice_netlist


_GND_NAMES = {"vss", "gnd", "agnd", "dgnd", "0", "gnda", "gndd"}
_SUP_NAMES = {"vdd", "vdda", "vddd", "vcc", "avdd", "dvdd"}


def _discover_inputs(
    target_dir: Optional[Path],
    spice_path: Optional[Path],
    spec_path: Optional[Path],
) -> Tuple[Path, Path, Optional[Path]]:
    """Resolve (block_dir, spice_netlist, spec_file) from explicit flags or directory scan."""
    if target_dir is not None:
        block_dir = target_dir.resolve()
    elif spice_path is not None:
        p = spice_path.resolve()
        block_dir = p.parent.parent if p.parent.name in ("spice", "netlist", "cir") else p.parent
    elif spec_path is not None:
        p = spec_path.resolve()
        block_dir = p.parent.parent if p.parent.name in ("spec", "specs", "docs") else p.parent
    else:
        block_dir = Path.cwd().resolve()

    if spice_path is None:
        candidates: List[Path] = []
        for pattern in ("spice/*.sp", "spice/*.cir", "spice/*.scs", "*.sp", "*.cir"):
            for f in sorted(block_dir.glob(pattern)):
                if not f.name.lower().startswith("tb_"):
                    candidates.append(f)
        if not candidates:
            raise FileNotFoundError(
                f"No SPICE netlist found under {block_dir}. Pass --spice <path/to/netlist.sp>."
            )
        spice_path = candidates[0]
    else:
        spice_path = spice_path.resolve()

    if spec_path is None:
        for pattern in ("spec/*.pdf", "spec/*.md", "spec/*.txt", "*.pdf", "*spec*.md", "*spec*.txt"):
            found = sorted(block_dir.glob(pattern))
            if found:
                spec_path = found[0]
                break
    else:
        spec_path = spec_path.resolve()

    return block_dir, spice_path, spec_path


def _find_rnm_common_dir(block_dir: Path) -> str:
    cur = block_dir
    for _ in range(5):
        cand = cur / "rnm_common"
        if cand.is_dir():
            return os.path.relpath(cand, block_dir).replace("\\", "/")
        if cur.parent == cur:
            break
        cur = cur.parent
    return "../../rnm_common"


def _classify_ports(subckt: SpiceSubckt) -> Dict[str, List[str]]:
    outputs: List[str] = []
    enables: List[str] = []
    selects: List[str] = []
    supplies: List[str] = []
    grounds: List[str] = []
    inputs: List[str] = []

    for port in subckt.ports:
        low = port.lower()
        if low in _GND_NAMES:
            grounds.append(port)
        elif low in _SUP_NAMES:
            supplies.append(port)
        elif any(tok in low for tok in ("out", "clk_o", "dout", "q")):
            outputs.append(port)
        elif low in ("en", "enable", "en_n", "pd", "pwdn", "rst", "reset"):
            enables.append(port)
        elif re.match(r"^(v?sel|cfg|trim|code|ctrl_b|bit)\d*$", low):
            selects.append(port)
        else:
            inputs.append(port)

    return {
        "inputs": inputs,
        "enables": enables,
        "selects": selects,
        "outputs": outputs,
        "supplies": supplies,
        "grounds": grounds,
    }


def _extract_spec_hints(spec_text: str) -> Dict[str, Any]:
    """Heuristically extract block category, thresholds, and tolerance hints from spec text."""
    low = spec_text.lower()

    # Detect block archetype
    if any(k in low for k in ("ring oscillator", "vco", "kvco", "oscillation frequency")):
        archetype = "oscillator"
    elif any(k in low for k in ("ldo", "low-dropout", "dropout", "voltage regulator", "load regulation")):
        archetype = "regulator"
    elif any(k in low for k in ("sar adc", "adc", "comparator", "quantizer")):
        archetype = "mixed_digital"
    else:
        archetype = "generic_analog"

    # Extract threshold hint (e.g. Vth = 0.9 V)
    vth = 0.9
    m_vth = re.search(r"vth\s*[=:]\s*`?([0-9]+(?:\.[0-9]+)?)\s*v", low)
    if m_vth:
        vth = float(m_vth.group(1))

    # Extract tolerance hints
    m_mv_ss = re.search(r"(?:steady[- ]state|accuracy|levels?)[^.\n]*?<=\s*([0-9]+(?:\.[0-9]+)?)\s*mv", low)
    max_ss_err = float(m_mv_ss.group(1)) / 1000.0 if m_mv_ss else 0.02

    m_mv_rmse = re.search(r"rmse\s*<=\s*([0-9]+(?:\.[0-9]+)?)\s*mv", low)
    max_rmse = float(m_mv_rmse.group(1)) / 1000.0 if m_mv_rmse else 0.035

    m_freq_pct = re.search(r"(?:freq|frequency)[^.\n]*?<=\s*([0-9]+(?:\.[0-9]+)?)\s*%", low)
    max_freq_pct = float(m_freq_pct.group(1)) if m_freq_pct else 2.0

    return {
        "archetype": archetype,
        "vth": vth,
        "max_ss_err": max_ss_err,
        "max_rmse": max_rmse,
        "max_freq_pct": max_freq_pct,
        "has_dropout": "dropout" in low,
        "has_load_step": any(k in low for k in ("load step", "load transient", "iload")),
        "has_soft_start": "soft-start" in low or "startup" in low,
    }


def _build_starter_tests(
    ports_info: Dict[str, List[str]],
    hints: Dict[str, Any],
) -> List[Dict[str, Any]]:
    primary_out = ports_info["outputs"][0] if ports_info["outputs"] else "vout"
    obs_signals = [
        *ports_info["inputs"],
        *ports_info["enables"],
        *ports_info["selects"],
        *(ports_info["outputs"] or [primary_out]),
    ]
    # Deduplicate preserving order
    obs_signals = list(dict.fromkeys(obs_signals))
    vth = hints["vth"]
    archetype = hints["archetype"]
    tests: List[Dict[str, Any]] = []

    if archetype == "regulator":
        if ports_info["selects"]:
            tests.append(
                {
                    "name": "vsel_sweep",
                    "description": "Programmable output voltage code sweep across select bus",
                    "spice_tb": "spice/tb_vsel_sweep.sp",
                    "rnm_tb": "tb/tb_vsel_sweep.sv",
                    "signals": obs_signals,
                    "t_stop": 340.0e-6,
                    "dt": 0.2e-6,
                    "checks": [
                        {
                            "signal": primary_out,
                            "mode": "waveform",
                            "t_start": 5.0e-6,
                            "t_end": 340.0e-6,
                            "max_rmse": hints["max_rmse"],
                            "min_correlation": 0.99,
                        }
                    ],
                }
            )
        if ports_info["enables"] or hints["has_soft_start"]:
            tests.append(
                {
                    "name": "enable_startup",
                    "description": "Enable soft-start ramp, active steady state, and shutdown discharge",
                    "spice_tb": "spice/tb_enable_startup.sp",
                    "rnm_tb": "tb/tb_enable_startup.sv",
                    "signals": [s for s in obs_signals if s in (*ports_info["inputs"], *ports_info["enables"], primary_out)] or obs_signals,
                    "t_stop": 110.0e-6,
                    "dt": 0.1e-6,
                    "checks": [
                        {
                            "signal": primary_out,
                            "mode": "steady_state",
                            "t_start": 2.0e-6,
                            "t_end": 8.0e-6,
                            "max_abs_err": 0.02,
                        },
                        {
                            "signal": primary_out,
                            "mode": "steady_state",
                            "t_start": 55.0e-6,
                            "t_end": 68.0e-6,
                            "max_abs_err": hints["max_ss_err"],
                        },
                        {
                            "signal": primary_out,
                            "mode": "waveform",
                            "t_start": 0.0,
                            "t_end": 110.0e-6,
                            "max_rmse": hints["max_rmse"],
                            "min_correlation": 0.99,
                        },
                    ],
                }
            )
        if hints["has_dropout"]:
            tests.append(
                {
                    "name": "line_dropout",
                    "description": "Input supply sweep covering UVLO, dropout tracking, and regulation",
                    "spice_tb": "spice/tb_line_dropout.sp",
                    "rnm_tb": "tb/tb_line_dropout.sv",
                    "signals": [*(ports_info["inputs"][:1]), primary_out],
                    "t_stop": 260.0e-6,
                    "dt": 0.2e-6,
                    "checks": [
                        {
                            "signal": primary_out,
                            "mode": "waveform",
                            "t_start": 0.0,
                            "t_end": 260.0e-6,
                            "max_rmse": round(hints["max_rmse"] + 0.005, 4),
                            "min_correlation": 0.99,
                        }
                    ],
                }
            )
        if hints["has_load_step"]:
            tests.append(
                {
                    "name": "load_step",
                    "description": "Load current step transient (light -> rated max -> light)",
                    "spice_tb": "spice/tb_load_step.sp",
                    "rnm_tb": "tb/tb_load_step.sv",
                    "signals": [*(ports_info["inputs"][:1]), primary_out],
                    "t_stop": 130.0e-6,
                    "dt": 0.1e-6,
                    "checks": [
                        {
                            "signal": primary_out,
                            "mode": "steady_state",
                            "t_start": 30.0e-6,
                            "t_end": 39.0e-6,
                            "max_abs_err": hints["max_ss_err"],
                        },
                        {
                            "signal": primary_out,
                            "mode": "waveform",
                            "t_start": 25.0e-6,
                            "t_end": 130.0e-6,
                            "max_rmse": hints["max_rmse"],
                        },
                    ],
                }
            )
    elif archetype == "oscillator":
        tests.append(
            {
                "name": "enable_startup",
                "description": "Enable startup, steady-state oscillation, and disable shutdown",
                "spice_tb": "spice/tb_enable_startup.sp",
                "rnm_tb": "tb/tb_enable_startup.sv",
                "signals": obs_signals,
                "t_stop": 600.0e-9,
                "dt": 0.25e-9,
                "checks": [
                    {
                        "signal": primary_out,
                        "mode": "steady_state",
                        "t_start": 5.0e-9,
                        "t_end": 45.0e-9,
                        "max_abs_err": 0.05,
                        "expect_oscillating": False,
                    },
                    {
                        "signal": primary_out,
                        "mode": "frequency",
                        "t_start": 80.0e-9,
                        "t_end": 440.0e-9,
                        "max_freq_err_pct": hints["max_freq_pct"],
                        "max_duty_err_pct": 4.0,
                        "threshold_hi": round(vth + 0.1, 3),
                        "threshold_lo": round(vth - 0.1, 3),
                    },
                ],
            }
        )
        tests.append(
            {
                "name": "control_sweep",
                "description": "Control input tuning sweep across active operating range",
                "spice_tb": "spice/tb_control_sweep.sp",
                "rnm_tb": "tb/tb_control_sweep.sv",
                "signals": obs_signals,
                "t_stop": 1000.0e-9,
                "dt": 0.25e-9,
                "checks": [
                    {
                        "signal": primary_out,
                        "mode": "frequency",
                        "t_start": 50.0e-9,
                        "t_end": 950.0e-9,
                        "max_freq_err_pct": hints["max_freq_pct"],
                        "threshold_hi": round(vth + 0.1, 3),
                        "threshold_lo": round(vth - 0.1, 3),
                    }
                ],
            }
        )
    else:
        mode = "digital" if archetype == "mixed_digital" else "waveform"
        check: Dict[str, Any] = {
            "signal": primary_out,
            "mode": mode,
            "t_start": 0.0,
            "t_end": 100.0e-6,
        }
        if mode == "digital":
            check["max_digital_mismatch_pct"] = 1.0
            check["threshold_hi"] = round(vth + 0.1, 3)
            check["threshold_lo"] = round(vth - 0.1, 3)
        else:
            check["max_rmse"] = hints["max_rmse"]
            check["min_correlation"] = 0.99
        tests.append(
            {
                "name": "functional_tran",
                "description": "Baseline transient functional verification (update windows/checks per spec)",
                "spice_tb": "spice/tb_functional_tran.sp",
                "rnm_tb": "tb/tb_functional_tran.sv",
                "signals": obs_signals,
                "t_stop": 100.0e-6,
                "dt": 0.1e-6,
                "checks": [check],
            }
        )

    return tests


def generate_flow_yaml(
    target_dir: Optional[str | Path] = None,
    spice_path: Optional[str | Path] = None,
    spec_path: Optional[str | Path] = None,
    out_path: Optional[str | Path] = None,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Auto-generate a starter flow.yaml from a SPICE netlist and optional specification."""
    block_dir, spice_file, spec_file = _discover_inputs(
        Path(target_dir) if target_dir else None,
        Path(spice_path) if spice_path else None,
        Path(spec_path) if spec_path else None,
    )

    net_info = parse_spice_netlist(spice_file)
    if not net_info.subckts:
        raise ValueError(f"No .subckt definitions found in SPICE netlist: {spice_file}")

    top_subckt = net_info.subckts[-1]
    block_name = top_subckt.name
    ports_info = _classify_ports(top_subckt)

    spec_text = ""
    if spec_file and spec_file.exists():
        spec_text = extract_spec_text(spec_file)["text"]
    hints = _extract_spec_hints(spec_text)

    dest = Path(out_path).resolve() if out_path else (block_dir / "flow.yaml").resolve()
    if dest.exists() and not overwrite:
        raise FileExistsError(f"{dest} already exists. Pass --force to overwrite.")

    rel_spice = os.path.relpath(spice_file, dest.parent).replace("\\", "/")
    rel_spec = os.path.relpath(spec_file, dest.parent).replace("\\", "/") if spec_file else None
    rel_common = _find_rnm_common_dir(dest.parent)

    tests = _build_starter_tests(ports_info, hints)

    doc: Dict[str, Any] = {
        "block_name": block_name,
        "spice_netlist": rel_spice,
        "rnm_model": f"rnm/rnm_{block_name}.sv",
        "rnm_common_dir": rel_common,
        "work_dir": "work",
        "analog_simulator": {"backend": "ngspice"},
        "digital_simulator": {"backend": "verilator", "dialect": "real"},
        "metadata": {
            "detected_archetype": hints["archetype"],
            "subckt_ports": top_subckt.ports,
            "port_classification": ports_info,
        },
        "tests": tests,
    }
    if rel_spec:
        # Insert spec right after block_name for readability
        ordered: Dict[str, Any] = {"block_name": block_name, "spec": rel_spec}
        for k, v in doc.items():
            if k != "block_name":
                ordered[k] = v
        doc = ordered

    header = (
        f"# Auto-generated starter flow.yaml for '{block_name}' via `rnm-flow init`\n"
        f"# Source SPICE : {rel_spice} (.subckt {block_name} {' '.join(top_subckt.ports)})\n"
        f"# Source Spec  : {rel_spec or '(none)'}\n"
        f"# Detected Type: {hints['archetype']}\n"
        "#\n"
        "# Review and refine testbench paths, time windows, and tolerances as needed.\n\n"
    )
    yaml_body = yaml.safe_dump(doc, sort_keys=False, default_flow_style=False)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(header + yaml_body, encoding="utf-8")

    return {
        "output_path": str(dest),
        "block_name": block_name,
        "detected_archetype": hints["archetype"],
        "spice_netlist": str(spice_file),
        "spec": str(spec_file) if spec_file else None,
        "subckt_ports": top_subckt.ports,
        "port_classification": ports_info,
        "generated_tests": [t["name"] for t in tests],
    }
