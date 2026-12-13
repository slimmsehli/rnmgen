"""AMS waveform, frequency-domain, steady-state, and digital comparison engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
import numpy as np

from .config import MetricTolerance, TestCaseConfig
from .waveform import WaveformSet, analyze_oscillation


@dataclass
class CheckResult:
    signal: str
    mode: str
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    violations: List[str] = field(default_factory=list)
    hints: List[str] = field(default_factory=list)
    window: Dict[str, Optional[float]] = field(default_factory=dict)


@dataclass
class TestComparisonReport:
    test_name: str
    description: str
    passed: bool
    checks: List[CheckResult] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "test_name": self.test_name,
            "description": self.description,
            "passed": self.passed,
            "checks": [asdict(c) for c in self.checks],
        }


def _common_grid(ref_t: np.ndarray, dut_t: np.ndarray, n_max: int = 4000) -> np.ndarray:
    t0 = max(float(ref_t[0]), float(dut_t[0]))
    t1 = min(float(ref_t[-1]), float(dut_t[-1]))
    if t1 <= t0:
        raise ValueError(f"Non-overlapping time windows: ref=[{ref_t[0]}, {ref_t[-1]}], dut=[{dut_t[0]}, {dut_t[-1]}]")
    n_pts = min(max(len(ref_t), len(dut_t)), n_max)
    n_pts = max(n_pts, 100)
    return np.linspace(t0, t1, n_pts, dtype=np.float64)


def _eval_waveform_check(ref: WaveformSet, dut: WaveformSet, tol: MetricTolerance) -> CheckResult:
    grid = _common_grid(ref.time, dut.time)
    r = ref.resample(grid).signals[tol.signal]
    d = dut.resample(grid).signals[tol.signal]

    diff = d - r
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    mae = float(np.mean(np.abs(diff)))
    max_abs = float(np.max(np.abs(diff)))
    span = float(np.max(r) - np.min(r))
    nrmse_pct = (100.0 * rmse / span) if span > 1e-12 else (0.0 if rmse < 1e-12 else 100.0)

    if np.std(r) > 1e-12 and np.std(d) > 1e-12:
        corr = float(np.corrcoef(r, d)[0, 1])
    else:
        corr = 1.0 if rmse < 1e-6 else 0.0

    violations: List[str] = []
    hints: List[str] = []

    if tol.max_rmse is not None and rmse > tol.max_rmse:
        violations.append(f"rmse={rmse:.6g} > max_rmse={tol.max_rmse:.6g}")
    if tol.max_abs_err is not None and max_abs > tol.max_abs_err:
        violations.append(f"max_abs_err={max_abs:.6g} > max_abs_err={tol.max_abs_err:.6g}")
    if tol.max_nrmse_pct is not None and nrmse_pct > tol.max_nrmse_pct:
        violations.append(f"nrmse_pct={nrmse_pct:.3f}% > max_nrmse_pct={tol.max_nrmse_pct:.3f}%")
    if tol.min_correlation is not None and corr < tol.min_correlation:
        violations.append(f"correlation={corr:.4f} < min_correlation={tol.min_correlation:.4f}")

    if violations:
        bias = float(np.mean(diff))
        if abs(bias) > 0.5 * rmse and rmse > 0:
            hints.append(f"Significant DC offset detected (mean RNM - SPICE = {bias:+.4g}); check output level/gain.")
        elif corr < 0.8:
            hints.append("Low waveform correlation; check polarity, delay/phase alignment, or time constant.")
        else:
            hints.append("Adjust transient slew rate, RC time constant, or static transfer parameters.")

    return CheckResult(
        signal=tol.signal,
        mode="waveform",
        passed=len(violations) == 0,
        metrics={
            "rmse": rmse,
            "mae": mae,
            "max_abs_err": max_abs,
            "nrmse_pct": nrmse_pct,
            "pearson_r": corr,
            "ref_min": float(np.min(r)),
            "ref_max": float(np.max(r)),
            "dut_min": float(np.min(d)),
            "dut_max": float(np.max(d)),
        },
        violations=violations,
        hints=hints,
        window={"t_start": tol.t_start, "t_end": tol.t_end},
    )


def _eval_frequency_check(ref: WaveformSet, dut: WaveformSet, tol: MetricTolerance) -> CheckResult:
    ref_m = analyze_oscillation(
        ref.time,
        ref.signals[tol.signal],
        threshold_hi=tol.threshold_hi,
        threshold_lo=tol.threshold_lo,
    )
    dut_m = analyze_oscillation(
        dut.time,
        dut.signals[tol.signal],
        threshold_hi=tol.threshold_hi,
        threshold_lo=tol.threshold_lo,
    )

    ref_osc = ref_m["avg_freq_hz"] is not None
    dut_osc = dut_m["avg_freq_hz"] is not None

    violations: List[str] = []
    hints: List[str] = []
    metrics: Dict[str, Any] = {
        "ref_oscillating": ref_osc,
        "dut_oscillating": dut_osc,
        "ref_freq_hz": ref_m["avg_freq_hz"],
        "dut_freq_hz": dut_m["avg_freq_hz"],
        "ref_period_s": ref_m["avg_period_s"],
        "dut_period_s": dut_m["avg_period_s"],
        "ref_duty_pct": ref_m["duty_cycle_pct"],
        "dut_duty_pct": dut_m["duty_cycle_pct"],
        "ref_startup_s": ref_m["startup_time_s"],
        "dut_startup_s": dut_m["startup_time_s"],
        "ref_vpp": ref_m["v_pp"],
        "dut_vpp": dut_m["v_pp"],
        "ref_edges": ref_m["rising_edge_count"],
        "dut_edges": dut_m["rising_edge_count"],
    }

    if tol.expect_oscillating is False:
        if dut_osc:
            violations.append(f"Expected non-oscillating state, but RNM oscillated at {dut_m['avg_freq_hz']:.4g} Hz")
            hints.append("Check enable gating or sub-threshold Vctrl cutoff threshold in RNM model.")
        if ref_osc:
            violations.append(f"Expected non-oscillating state, but SPICE oscillated at {ref_m['avg_freq_hz']:.4g} Hz")
        return CheckResult(
            signal=tol.signal,
            mode="frequency",
            passed=len(violations) == 0,
            metrics=metrics,
            violations=violations,
            hints=hints,
            window={"t_start": tol.t_start, "t_end": tol.t_end},
        )

    if not ref_osc:
        violations.append("SPICE reference did not oscillate in the check window.")
        hints.append("Verify SPICE stimulus, initial condition (.ic), or simulation window length.")
    if not dut_osc:
        violations.append("RNM model did not oscillate in the check window.")
        hints.append("Verify RNM enable/Vctrl threshold, phase accumulator update, and timestep.")

    if ref_osc and dut_osc:
        ref_f = float(ref_m["avg_freq_hz"])  # type: ignore[arg-type]
        dut_f = float(dut_m["avg_freq_hz"])  # type: ignore[arg-type]
        freq_err_pct = 100.0 * (dut_f - ref_f) / ref_f
        metrics["freq_err_pct"] = freq_err_pct
        metrics["abs_freq_err_pct"] = abs(freq_err_pct)

        if tol.max_freq_err_pct is not None and abs(freq_err_pct) > tol.max_freq_err_pct:
            violations.append(
                f"freq_err_pct={freq_err_pct:+.3f}% (RNM={dut_f/1e6:.4f} MHz vs SPICE={ref_f/1e6:.4f} MHz, "
                f"limit=±{tol.max_freq_err_pct:.2f}%)"
            )
            direction = "high" if freq_err_pct > 0 else "low"
            hints.append(
                f"RNM frequency is {abs(freq_err_pct):.2f}% too {direction} in window "
                f"[{tol.t_start}, {tol.t_end}]; refine f(Vctrl) lookup/polynomial coefficients."
            )

        if ref_m["duty_cycle_pct"] is not None and dut_m["duty_cycle_pct"] is not None:
            duty_err = abs(float(dut_m["duty_cycle_pct"]) - float(ref_m["duty_cycle_pct"]))
            metrics["duty_err_pct"] = duty_err
            if tol.max_duty_err_pct is not None and duty_err > tol.max_duty_err_pct:
                violations.append(f"duty_err_pct={duty_err:.2f}% > max_duty_err_pct={tol.max_duty_err_pct:.2f}%")
                hints.append("Adjust output duty-cycle threshold in RNM phase-to-output mapping.")

        if ref_m["startup_time_s"] is not None and dut_m["startup_time_s"] is not None:
            startup_err = abs(float(dut_m["startup_time_s"]) - float(ref_m["startup_time_s"]))
            metrics["startup_err_s"] = startup_err
            if tol.max_startup_err_s is not None and startup_err > tol.max_startup_err_s:
                violations.append(f"startup_err_s={startup_err:.3e}s > max_startup_err_s={tol.max_startup_err_s:.3e}s")
                hints.append("Adjust startup delay / initial phase offset upon enable assertion.")

    return CheckResult(
        signal=tol.signal,
        mode="frequency",
        passed=len(violations) == 0,
        metrics=metrics,
        violations=violations,
        hints=hints,
        window={"t_start": tol.t_start, "t_end": tol.t_end},
    )


def _eval_steady_state_check(ref: WaveformSet, dut: WaveformSet, tol: MetricTolerance) -> CheckResult:
    r = ref.signals[tol.signal]
    d = dut.signals[tol.signal]
    ref_mean = float(np.mean(r))
    dut_mean = float(np.mean(d))
    abs_err = abs(dut_mean - ref_mean)
    ref_p2p = float(np.max(r) - np.min(r))
    dut_p2p = float(np.max(d) - np.min(d))

    violations: List[str] = []
    hints: List[str] = []
    if tol.max_abs_err is not None and abs_err > tol.max_abs_err:
        violations.append(f"steady_state_err={abs_err:.4g} (RNM={dut_mean:.4g}, SPICE={ref_mean:.4g}) > {tol.max_abs_err:.4g}")
        hints.append("Verify DC idle / disabled output voltage level in RNM model.")
    if tol.expect_oscillating is False and dut_p2p > (tol.threshold_hi - tol.threshold_lo):
        violations.append(f"Expected quiet steady state, but RNM peak-to-peak swing is {dut_p2p:.4g}V")
        hints.append("Ensure RNM disables oscillation cleanly when disabled or below Vctrl threshold.")

    return CheckResult(
        signal=tol.signal,
        mode="steady_state",
        passed=len(violations) == 0,
        metrics={
            "ref_mean": ref_mean,
            "dut_mean": dut_mean,
            "abs_err": abs_err,
            "ref_vpp": ref_p2p,
            "dut_vpp": dut_p2p,
        },
        violations=violations,
        hints=hints,
        window={"t_start": tol.t_start, "t_end": tol.t_end},
    )


def _eval_digital_check(ref: WaveformSet, dut: WaveformSet, tol: MetricTolerance) -> CheckResult:
    grid = _common_grid(ref.time, dut.time)
    mid = 0.5 * (tol.threshold_hi + tol.threshold_lo)
    r_bin = (ref.resample(grid).signals[tol.signal] >= mid).astype(np.int32)
    d_bin = (dut.resample(grid).signals[tol.signal] >= mid).astype(np.int32)
    mismatch_pct = 100.0 * float(np.mean(r_bin != d_bin))

    violations: List[str] = []
    hints: List[str] = []
    limit = tol.max_digital_mismatch_pct if tol.max_digital_mismatch_pct is not None else 1.0
    if mismatch_pct > limit:
        violations.append(f"digital_mismatch_pct={mismatch_pct:.3f}% > {limit:.3f}%")
        hints.append("Check logic threshold, output polarity, or propagation delay.")

    return CheckResult(
        signal=tol.signal,
        mode="digital",
        passed=len(violations) == 0,
        metrics={"mismatch_pct": mismatch_pct, "threshold": mid},
        violations=violations,
        hints=hints,
        window={"t_start": tol.t_start, "t_end": tol.t_end},
    )


def compare_test_case(
    test: TestCaseConfig,
    ref_wf: WaveformSet,
    dut_wf: WaveformSet,
) -> TestComparisonReport:
    """Run all configured metric checks for a single test case."""
    results: List[CheckResult] = []

    for tol in test.checks:
        if tol.signal not in ref_wf.signals:
            results.append(
                CheckResult(
                    signal=tol.signal,
                    mode=tol.mode,
                    passed=False,
                    violations=[f"Signal '{tol.signal}' missing from SPICE waveform ({ref_wf.signal_names})"],
                )
            )
            continue
        if tol.signal not in dut_wf.signals:
            results.append(
                CheckResult(
                    signal=tol.signal,
                    mode=tol.mode,
                    passed=False,
                    violations=[f"Signal '{tol.signal}' missing from RNM waveform ({dut_wf.signal_names})"],
                )
            )
            continue

        ref_win = ref_wf.slice_time(tol.t_start, tol.t_end)
        dut_win = dut_wf.slice_time(tol.t_start, tol.t_end)

        if len(ref_win.time) < 2 or len(dut_win.time) < 2:
            results.append(
                CheckResult(
                    signal=tol.signal,
                    mode=tol.mode,
                    passed=False,
                    violations=[
                        f"Insufficient samples in window [{tol.t_start}, {tol.t_end}]: "
                        f"SPICE={len(ref_win.time)}, RNM={len(dut_win.time)}"
                    ],
                )
            )
            continue

        mode = tol.mode.lower()
        if mode == "waveform":
            results.append(_eval_waveform_check(ref_win, dut_win, tol))
        elif mode == "frequency":
            results.append(_eval_frequency_check(ref_win, dut_win, tol))
        elif mode == "steady_state":
            results.append(_eval_steady_state_check(ref_win, dut_win, tol))
        elif mode == "digital":
            results.append(_eval_digital_check(ref_win, dut_win, tol))
        else:
            results.append(
                CheckResult(
                    signal=tol.signal,
                    mode=tol.mode,
                    passed=False,
                    violations=[f"Unsupported check mode '{tol.mode}'"],
                )
            )

    overall_pass = all(c.passed for c in results) if results else False
    return TestComparisonReport(
        test_name=test.name,
        description=test.description,
        passed=overall_pass,
        checks=results,
    )
