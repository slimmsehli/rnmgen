"""Command-line interface for agentic-rnm-flow."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from .compare import compare_test_case
from .config import FlowConfig, TestCaseConfig, load_flow_config
from .init_flow import generate_flow_yaml
from .plot import render_waveform_comparison_svg
from .simulators import get_analog_simulator, get_digital_simulator, list_simulators
from .spec_parser import extract_spec_text, parse_spice_netlist
from .waveform import WaveformSet


def _select_tests(flow: FlowConfig, case_name: Optional[str]) -> List[TestCaseConfig]:
    if case_name:
        return [flow.get_test(case_name)]
    return list(flow.tests)


def cmd_list_simulators(_args: argparse.Namespace) -> int:
    print(json.dumps(list_simulators(), indent=2))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    summary = generate_flow_yaml(
        target_dir=args.dir,
        spice_path=args.spice,
        spec_path=args.spec,
        out_path=args.out,
        overwrite=args.force,
    )
    print(json.dumps(summary, indent=2))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    flow = load_flow_config(args.config)
    netlist_info = parse_spice_netlist(flow.spice_netlist)
    spec_info = extract_spec_text(flow.spec_path) if flow.spec_path and flow.spec_path.exists() else None

    payload: Dict[str, Any] = {
        "block_name": flow.block_name,
        "analog_simulator": flow.analog_sim.backend,
        "digital_simulator": flow.digital_sim.backend,
        "digital_dialect": flow.digital_sim.dialect,
        "rnm_model": str(flow.rnm_model),
        "rnm_model_exists": flow.rnm_model.exists(),
        "spice_netlist": {
            "path": netlist_info.path,
            "title": netlist_info.title,
            "models": netlist_info.models,
            "global_params": netlist_info.global_params,
            "subckts": [asdict(s) for s in netlist_info.subckts],
        },
        "spec": spec_info,
        "tests": [
            {
                "name": t.name,
                "description": t.description,
                "signals": t.signals,
                "params": t.params,
                "checks": [asdict(c) for c in t.checks],
            }
            for t in flow.tests
        ],
    }

    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(json.dumps(payload, indent=2))
    return 0


def cmd_run_spice(args: argparse.Namespace) -> int:
    flow = load_flow_config(args.config)
    sim = get_analog_simulator(flow.analog_sim)
    tests = _select_tests(flow, args.case)

    results = []
    all_ok = True
    for tc in tests:
        res = sim.run_test(flow, tc)
        all_ok &= res.success
        results.append(
            {
                "test_name": res.test_name,
                "simulator": res.simulator,
                "success": res.success,
                "elapsed_s": round(res.elapsed_s, 3),
                "waveform_csv": str(res.waveform_csv) if res.waveform_csv else None,
                "log_path": str(res.log_path),
                "error_summary": res.error_summary,
                "metadata": res.metadata,
            }
        )

    print(json.dumps({"stage": "run-spice", "passed": all_ok, "results": results}, indent=2))
    return 0 if all_ok else 1


def cmd_run_rnm(args: argparse.Namespace) -> int:
    flow = load_flow_config(args.config)
    sim = get_digital_simulator(flow.digital_sim)
    tests = _select_tests(flow, args.case)

    results = []
    all_ok = True
    for tc in tests:
        res = sim.run_test(flow, tc)
        all_ok &= res.success
        results.append(
            {
                "test_name": res.test_name,
                "simulator": res.simulator,
                "success": res.success,
                "elapsed_s": round(res.elapsed_s, 3),
                "waveform_csv": str(res.waveform_csv) if res.waveform_csv else None,
                "log_path": str(res.log_path),
                "error_summary": res.error_summary,
                "metadata": res.metadata,
            }
        )

    print(json.dumps({"stage": "run-rnm", "passed": all_ok, "results": results}, indent=2))
    return 0 if all_ok else 1


def _run_compare(flow: FlowConfig, tests: List[TestCaseConfig], make_plots: bool) -> Dict[str, Any]:
    reports = []
    plots: List[str] = []
    all_pass = True

    for tc in tests:
        spice_csv = flow.work_dir / "spice" / f"{tc.name}.csv"
        rnm_csv = flow.work_dir / "rnm" / f"{tc.name}.csv"
        if not spice_csv.exists():
            raise FileNotFoundError(f"Missing SPICE golden waveform: {spice_csv}. Run `rnm-flow run-spice` first.")
        if not rnm_csv.exists():
            raise FileNotFoundError(f"Missing RNM waveform: {rnm_csv}. Run `rnm-flow run-rnm` first.")

        ref_wf = WaveformSet.load_csv(spice_csv)
        dut_wf = WaveformSet.load_csv(rnm_csv)
        rep = compare_test_case(tc, ref_wf, dut_wf)
        all_pass &= rep.passed
        reports.append(rep.to_dict())

        if make_plots:
            freq_sig = next((c.signal for c in tc.checks if c.mode == "frequency"), None)
            svg_path = flow.work_dir / "reports" / f"{tc.name}_compare.svg"
            render_waveform_comparison_svg(
                title=f"{flow.block_name} — {tc.name} ({'PASS' if rep.passed else 'FAIL'})",
                ref_wf=ref_wf,
                dut_wf=dut_wf,
                signals=tc.signals,
                out_path=svg_path,
                include_inst_freq_for=freq_sig,
            )
            plots.append(str(svg_path))

    summary = {
        "block_name": flow.block_name,
        "analog_simulator": flow.analog_sim.backend,
        "digital_simulator": flow.digital_sim.backend,
        "digital_dialect": flow.digital_sim.dialect,
        "passed": all_pass,
        "tests": reports,
        "plots": plots,
    }

    report_json = flow.work_dir / "reports" / "validation_report.json"
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    summary["report_path"] = str(report_json)
    return summary


def cmd_compare(args: argparse.Namespace) -> int:
    flow = load_flow_config(args.config)
    tests = _select_tests(flow, args.case)
    summary = _run_compare(flow, tests, make_plots=args.plot)
    print(json.dumps(summary, indent=2))
    return 0 if summary["passed"] else 1


def cmd_validate(args: argparse.Namespace) -> int:
    flow = load_flow_config(args.config)
    tests = _select_tests(flow, args.case)

    analog_sim = get_analog_simulator(flow.analog_sim)
    digital_sim = get_digital_simulator(flow.digital_sim)

    # 1. Run SPICE if missing or forced
    for tc in tests:
        spice_csv = flow.work_dir / "spice" / f"{tc.name}.csv"
        if args.force_spice or not spice_csv.exists():
            res = analog_sim.run_test(flow, tc)
            if not res.success:
                print(
                    json.dumps(
                        {
                            "stage": "run-spice",
                            "passed": False,
                            "test_name": tc.name,
                            "error": res.error_summary,
                            "log_path": str(res.log_path),
                        },
                        indent=2,
                    )
                )
                return 1

    # 2. Always re-run RNM
    for tc in tests:
        res = digital_sim.run_test(flow, tc)
        if not res.success:
            print(
                json.dumps(
                    {
                        "stage": "run-rnm",
                        "passed": False,
                        "test_name": tc.name,
                        "error": res.error_summary,
                        "log_path": str(res.log_path),
                    },
                    indent=2,
                )
            )
            return 1

    # 3. Compare
    summary = _run_compare(flow, tests, make_plots=args.plot)
    print(json.dumps(summary, indent=2))
    return 0 if summary["passed"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rnm-flow",
        description="Portable agentic RNM generation and SPICE-vs-digital validation CLI",
    )
    sub = p.add_subparsers(dest="command", required=True)

    sp_list = sub.add_parser("list-simulators", help="List registered analog and digital simulator adapters")
    sp_list.set_defaults(func=cmd_list_simulators)

    sp_init = sub.add_parser("init", help="Auto-generate a starter flow.yaml from a SPICE netlist and spec")
    sp_init.add_argument("dir", nargs="?", help="Block directory containing spice/ and spec/ (optional if --spice is given)")
    sp_init.add_argument("--spice", help="Path to SPICE netlist (.sp/.cir)")
    sp_init.add_argument("--spec", help="Path to analog specification (.pdf/.md/.txt)")
    sp_init.add_argument("--out", help="Output path for generated flow.yaml (default: <dir>/flow.yaml)")
    sp_init.add_argument("--force", action="store_true", help="Overwrite existing flow.yaml if present")
    sp_init.set_defaults(func=cmd_init)

    sp_insp = sub.add_parser("inspect", help="Parse PDF/text spec and SPICE netlist into structured JSON")
    sp_insp.add_argument("config", help="Path to flow.yaml")
    sp_insp.add_argument("--out", help="Optional path to write JSON summary")
    sp_insp.set_defaults(func=cmd_inspect)

    sp_spice = sub.add_parser("run-spice", help="Run analog SPICE reference simulations and extract golden waveforms")
    sp_spice.add_argument("config", help="Path to flow.yaml")
    sp_spice.add_argument("--case", help="Run a single named test case")
    sp_spice.set_defaults(func=cmd_run_spice)

    sp_rnm = sub.add_parser("run-rnm", help="Compile and simulate the SV-RNM model in the digital simulator")
    sp_rnm.add_argument("config", help="Path to flow.yaml")
    sp_rnm.add_argument("--case", help="Run a single named test case")
    sp_rnm.set_defaults(func=cmd_run_rnm)

    sp_cmp = sub.add_parser("compare", help="Compare SPICE golden waveforms against RNM waveforms")
    sp_cmp.add_argument("config", help="Path to flow.yaml")
    sp_cmp.add_argument("--case", help="Compare a single named test case")
    sp_cmp.add_argument("--plot", action="store_true", help="Generate SVG comparison plots")
    sp_cmp.set_defaults(func=cmd_compare)

    sp_val = sub.add_parser("validate", help="End-to-end validation: SPICE (cached) -> RNM -> Compare")
    sp_val.add_argument("config", help="Path to flow.yaml")
    sp_val.add_argument("--case", help="Validate a single named test case")
    sp_val.add_argument("--force-spice", action="store_true", help="Re-run SPICE even if golden CSVs exist")
    sp_val.add_argument("--plot", action="store_true", help="Generate SVG comparison plots")
    sp_val.set_defaults(func=cmd_validate)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
