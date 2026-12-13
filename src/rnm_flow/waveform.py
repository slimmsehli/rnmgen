"""Canonical waveform representation, parsing, resampling, and AMS signal analysis."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
import numpy as np


@dataclass
class WaveformSet:
    """Canonical multi-signal waveform container with monotonic time axis (seconds)."""

    time: np.ndarray
    signals: Dict[str, np.ndarray]

    def __post_init__(self) -> None:
        self.time = np.asarray(self.time, dtype=np.float64)
        self.signals = {k: np.asarray(v, dtype=np.float64) for k, v in self.signals.items()}
        if self.time.ndim != 1:
            raise ValueError("time array must be 1D")
        n = len(self.time)
        for name, arr in self.signals.items():
            if len(arr) != n:
                raise ValueError(f"Signal '{name}' length ({len(arr)}) != time length ({n})")

    @property
    def signal_names(self) -> List[str]:
        return list(self.signals.keys())

    def slice_time(self, t_start: Optional[float] = None, t_end: Optional[float] = None) -> "WaveformSet":
        mask = np.ones(len(self.time), dtype=bool)
        if t_start is not None:
            mask &= self.time >= t_start
        if t_end is not None:
            mask &= self.time <= t_end
        return WaveformSet(
            time=self.time[mask],
            signals={k: v[mask] for k, v in self.signals.items()},
        )

    def resample(self, target_time: np.ndarray) -> "WaveformSet":
        """Linearly interpolate all signals onto target_time (handling duplicate timestamps)."""
        t_clean, unique_idx = np.unique(self.time, return_index=True)
        out = {}
        for name, arr in self.signals.items():
            out[name] = np.interp(target_time, t_clean, arr[unique_idx])
        return WaveformSet(time=np.asarray(target_time, dtype=np.float64), signals=out)

    def save_csv(self, path: str | Path) -> Path:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        names = self.signal_names
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["time", *names])
            for i in range(len(self.time)):
                row = [f"{self.time[i]:.12e}"] + [f"{self.signals[n][i]:.9e}" for n in names]
                writer.writerow(row)
        return out_path

    @classmethod
    def load_csv(cls, path: str | Path) -> "WaveformSet":
        p = Path(path)
        with p.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames or "time" not in reader.fieldnames:
                raise ValueError(f"CSV {p} must contain a 'time' header column")
            sig_names = [c for c in reader.fieldnames if c != "time"]
            times: List[float] = []
            cols: Dict[str, List[float]] = {s: [] for s in sig_names}
            for row in reader:
                if not row or row.get("time") in (None, ""):
                    continue
                times.append(float(row["time"]))
                for s in sig_names:
                    cols[s].append(float(row[s]))
        return cls(time=np.array(times, dtype=np.float64), signals={s: np.array(v) for s, v in cols.items()})


def parse_ngspice_wrdata(path: str | Path, signal_names: Sequence[str]) -> WaveformSet:
    """Parse ngspice `wrdata` output.

    ngspice `wrdata file v(a) v(b) ...` writes alternating (time, value) pairs per vector:
      col 0: time_0, col 1: sig0, col 2: time_1, col 3: sig1, ...
    If the number of columns equals len(signal_names) + 1 (single shared time column),
    handle that format as well.
    """
    p = Path(path)
    rows: List[List[float]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("*", "#", ";")):
            continue
        parts = stripped.split()
        try:
            vals = [float(tok) for tok in parts]
        except ValueError:
            continue
        rows.append(vals)

    if not rows:
        raise ValueError(f"No numeric waveform rows found in ngspice wrdata file: {p}")

    mat = np.asarray(rows, dtype=np.float64)
    ncols = mat.shape[1]
    n_sigs = len(signal_names)

    if ncols == 2 * n_sigs:
        time = mat[:, 0]
        signals = {name: mat[:, 2 * idx + 1] for idx, name in enumerate(signal_names)}
    elif ncols == n_sigs + 1:
        time = mat[:, 0]
        signals = {name: mat[:, idx + 1] for idx, name in enumerate(signal_names)}
    else:
        raise ValueError(
            f"Unexpected column count {ncols} in {p} for {n_sigs} signals {list(signal_names)} "
            f"(expected {2 * n_sigs} or {n_sigs + 1})"
        )

    return WaveformSet(time=time, signals=signals)


def extract_edges(
    time: np.ndarray,
    values: np.ndarray,
    threshold_hi: float = 1.0,
    threshold_lo: float = 0.8,
) -> Tuple[np.ndarray, np.ndarray]:
    """Extract sub-sample linearly interpolated rising and falling edge times with hysteresis."""
    if len(time) < 2:
        return np.array([]), np.array([])

    mid = 0.5 * (threshold_hi + threshold_lo)
    state = 1 if values[0] >= mid else 0
    rising: List[float] = []
    falling: List[float] = []

    for i in range(1, len(values)):
        v0, v1 = float(values[i - 1]), float(values[i])
        t0, t1 = float(time[i - 1]), float(time[i])
        if state == 0 and v1 >= threshold_hi:
            # Linear interpolation for crossing threshold_hi
            frac = (threshold_hi - v0) / (v1 - v0) if v1 != v0 else 0.0
            frac = min(max(frac, 0.0), 1.0)
            rising.append(t0 + frac * (t1 - t0))
            state = 1
        elif state == 1 and v1 <= threshold_lo:
            frac = (threshold_lo - v0) / (v1 - v0) if v1 != v0 else 0.0
            frac = min(max(frac, 0.0), 1.0)
            falling.append(t0 + frac * (t1 - t0))
            state = 0

    return np.asarray(rising, dtype=np.float64), np.asarray(falling, dtype=np.float64)


def analyze_oscillation(
    time: np.ndarray,
    values: np.ndarray,
    threshold_hi: float = 1.0,
    threshold_lo: float = 0.8,
    skip_initial_edges: int = 1,
) -> Dict[str, Optional[float]]:
    """Compute oscillation metrics (frequency, period, duty cycle, startup time, amplitude)."""
    rising, falling = extract_edges(time, values, threshold_hi=threshold_hi, threshold_lo=threshold_lo)
    v_min = float(np.min(values)) if len(values) else 0.0
    v_max = float(np.max(values)) if len(values) else 0.0
    v_pp = v_max - v_min

    result: Dict[str, Optional[float]] = {
        "rising_edge_count": float(len(rising)),
        "falling_edge_count": float(len(falling)),
        "v_min": v_min,
        "v_max": v_max,
        "v_pp": v_pp,
        "startup_time_s": float(rising[0]) if len(rising) >= 1 else None,
        "avg_period_s": None,
        "avg_freq_hz": None,
        "std_freq_hz": None,
        "duty_cycle_pct": None,
    }

    if len(rising) < 2:
        return result

    use_rising = rising[skip_initial_edges:] if len(rising) > skip_initial_edges + 1 else rising
    periods = np.diff(use_rising)
    periods = periods[periods > 0]
    if len(periods) == 0:
        return result

    avg_period = float(np.mean(periods))
    inst_freqs = 1.0 / periods
    result["avg_period_s"] = avg_period
    result["avg_freq_hz"] = 1.0 / avg_period
    result["std_freq_hz"] = float(np.std(inst_freqs))

    # Duty cycle: pair each rising edge with the next falling edge before the following rising edge
    duties: List[float] = []
    for idx in range(len(use_rising) - 1):
        t_r0 = use_rising[idx]
        t_r1 = use_rising[idx + 1]
        f_between = falling[(falling > t_r0) & (falling < t_r1)]
        if len(f_between) > 0:
            duties.append(100.0 * (float(f_between[0]) - float(t_r0)) / (float(t_r1) - float(t_r0)))
    if duties:
        result["duty_cycle_pct"] = float(np.mean(duties))

    return result
