"""Open-source ngspice analog reference simulator adapter."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Dict

from ..config import FlowConfig, TestCaseConfig
from ..waveform import parse_ngspice_wrdata
from .base import AnalogSimulator, SimResult, register_analog_simulator


def _render_template(text: str, mapping: Dict[str, str]) -> str:
    rendered = text
    for key, val in mapping.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", val)
    return rendered


@register_analog_simulator
class NgspiceAdapter(AnalogSimulator):
    """Runs SPICE testbenches in batch mode via ngspice and converts wrdata to CSV."""

    name = "ngspice"
    default_executable = "ngspice"

    def run_test(self, flow: FlowConfig, test: TestCaseConfig) -> SimResult:
        if not self.is_available():
            raise RuntimeError(f"Analog simulator executable '{self.executable}' not found on PATH.")

        out_dir = flow.work_dir / "spice" / test.name
        out_dir.mkdir(parents=True, exist_ok=True)

        tb_src = flow.resolve(test.spice_tb)
        if not tb_src.exists():
            raise FileNotFoundError(f"SPICE testbench not found: {tb_src}")

        raw_out = out_dir / "wrdata.txt"
        csv_out = flow.work_dir / "spice" / f"{test.name}.csv"
        rendered_deck = out_dir / f"{test.name}_deck.sp"
        log_path = out_dir / "ngspice.log"

        placeholders: Dict[str, str] = {
            "NETLIST_PATH": str(flow.spice_netlist),
            "OUTPUT_RAW": str(raw_out),
            "WORK_DIR": str(out_dir),
            "T_STOP": str(test.t_stop) if test.t_stop is not None else "",
            "DT": str(test.dt) if test.dt is not None else "",
        }
        for k, v in test.params.items():
            placeholders[str(k)] = str(v)

        deck_text = _render_template(tb_src.read_text(encoding="utf-8"), placeholders)
        rendered_deck.write_text(deck_text, encoding="utf-8")

        cmd = [self.executable, "-b", *self.config.extra_args, str(rendered_deck)]
        t0 = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=str(out_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        elapsed = time.perf_counter() - t0

        full_log = f"=== COMMAND ===\n{' '.join(cmd)}\n\n=== STDOUT ===\n{proc.stdout}\n\n=== STDERR ===\n{proc.stderr}\n"
        log_path.write_text(full_log, encoding="utf-8")

        error_lines = [
            ln.strip()
            for ln in (proc.stdout + "\n" + proc.stderr).splitlines()
            if any(tok in ln.lower() for tok in ("error:", "aborted", "timestep too small", "no such file"))
        ]

        # ngspice <=26 appends ".data" to wrdata paths; newer versions use exact path.
        actual_raw = raw_out
        if not actual_raw.exists():
            alt_raw = Path(f"{raw_out}.data")
            if alt_raw.exists():
                actual_raw = alt_raw

        if proc.returncode != 0 or not actual_raw.exists():
            err = "; ".join(error_lines[:5]) or f"ngspice failed (rc={proc.returncode}) or did not write {raw_out.name}"
            return SimResult(
                simulator=self.name,
                test_name=test.name,
                success=False,
                returncode=proc.returncode,
                waveform_csv=None,
                log_path=log_path,
                command=cmd,
                elapsed_s=elapsed,
                error_summary=err,
            )

        wf = parse_ngspice_wrdata(actual_raw, test.signals)
        wf.save_csv(csv_out)

        return SimResult(
            simulator=self.name,
            test_name=test.name,
            success=True,
            returncode=proc.returncode,
            waveform_csv=csv_out,
            log_path=log_path,
            command=cmd,
            elapsed_s=elapsed,
            metadata={"samples": len(wf.time), "signals": wf.signal_names},
        )
