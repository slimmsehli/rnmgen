"""Open-source Verilator digital / SV-RNM simulator adapter."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import List

from ..config import FlowConfig, TestCaseConfig
from ..waveform import WaveformSet
from .base import DigitalSimulator, SimResult, register_digital_simulator


_DIALECT_DEFINE = {
    "real": "RNM_DIALECT_REAL",
    "nettype": "RNM_DIALECT_NETTYPE",
    "wreal": "RNM_DIALECT_WREAL",
}


@register_digital_simulator
class VerilatorAdapter(DigitalSimulator):
    """Compiles and simulates portable SystemVerilog RNM models using Verilator 5.x --binary --timing."""

    name = "verilator"
    default_executable = "verilator"

    def run_test(self, flow: FlowConfig, test: TestCaseConfig) -> SimResult:
        if not self.is_available():
            raise RuntimeError(f"Digital simulator executable '{self.executable}' not found on PATH.")

        out_dir = flow.work_dir / "rnm" / test.name
        obj_dir = out_dir / "obj_dir"
        out_dir.mkdir(parents=True, exist_ok=True)

        tb_src = flow.resolve(test.rnm_tb)
        if not tb_src.exists():
            raise FileNotFoundError(f"RNM testbench not found: {tb_src}")
        if not flow.rnm_model.exists():
            raise FileNotFoundError(f"RNM model not found: {flow.rnm_model}")

        csv_out = flow.work_dir / "rnm" / f"{test.name}.csv"
        log_path = out_dir / "verilator.log"
        bin_name = f"V_{test.name}"

        dialect_define = _DIALECT_DEFINE.get(self.config.dialect.lower(), "RNM_DIALECT_REAL")

        sv_sources: List[str] = []
        rnm_pkg = flow.rnm_common_dir / "rnm_pkg.sv"
        if rnm_pkg.exists():
            sv_sources.append(str(rnm_pkg))
        sv_sources.append(str(flow.rnm_model))
        sv_sources.append(str(tb_src))

        inc_flags = [f"-I{flow.rnm_common_dir}", f"-I{flow.rnm_model.parent}", f"-I{tb_src.parent}"]
        for d in self.config.include_dirs:
            inc_flags.append(f"-I{flow.resolve(d)}")

        compile_cmd = [
            self.executable,
            "--binary",
            "--timing",
            "-Wall",
            "-Wno-DECLFILENAME",
            "-Wno-TIMESCALEMOD",
            f"-D{dialect_define}",
            "-Mdir",
            str(obj_dir),
            "-o",
            bin_name,
            *inc_flags,
            *self.config.extra_args,
            *sv_sources,
        ]

        t0 = time.perf_counter()
        c_proc = subprocess.run(
            compile_cmd,
            cwd=str(out_dir),
            capture_output=True,
            text=True,
            check=False,
        )

        sim_bin = obj_dir / bin_name
        run_cmd: List[str] = []
        r_stdout = ""
        r_stderr = ""
        rc = c_proc.returncode

        if c_proc.returncode == 0 and sim_bin.exists():
            run_cmd = [str(sim_bin), f"+OUT_CSV={csv_out}"]
            for k, v in test.params.items():
                run_cmd.append(f"+{k}={v}")
            if test.t_stop is not None:
                run_cmd.append(f"+T_STOP={test.t_stop}")
            if test.dt is not None:
                run_cmd.append(f"+DT={test.dt}")

            r_proc = subprocess.run(
                run_cmd,
                cwd=str(out_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            r_stdout = r_proc.stdout
            r_stderr = r_proc.stderr
            rc = r_proc.returncode

        elapsed = time.perf_counter() - t0
        full_log = (
            f"=== COMPILE COMMAND ===\n{' '.join(compile_cmd)}\n\n"
            f"=== COMPILE STDOUT ===\n{c_proc.stdout}\n\n"
            f"=== COMPILE STDERR ===\n{c_proc.stderr}\n\n"
            f"=== RUN COMMAND ===\n{' '.join(run_cmd)}\n\n"
            f"=== RUN STDOUT ===\n{r_stdout}\n\n"
            f"=== RUN STDERR ===\n{r_stderr}\n"
        )
        log_path.write_text(full_log, encoding="utf-8")

        if rc != 0 or not csv_out.exists():
            err_lines = [
                ln.strip()
                for ln in (c_proc.stderr + "\n" + r_stderr).splitlines()
                if ln.strip()
            ]
            err = "; ".join(err_lines[:6]) or f"Verilator compile/run failed (rc={rc})"
            return SimResult(
                simulator=self.name,
                test_name=test.name,
                success=False,
                returncode=rc,
                waveform_csv=None,
                log_path=log_path,
                command=compile_cmd,
                elapsed_s=elapsed,
                error_summary=err,
            )

        wf = WaveformSet.load_csv(csv_out)
        return SimResult(
            simulator=self.name,
            test_name=test.name,
            success=True,
            returncode=0,
            waveform_csv=csv_out,
            log_path=log_path,
            command=run_cmd or compile_cmd,
            elapsed_s=elapsed,
            metadata={"samples": len(wf.time), "signals": wf.signal_names, "dialect": self.config.dialect},
        )
