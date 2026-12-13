"""Zero-dependency SVG waveform comparison plotter for SPICE vs RNM reports."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import List, Optional, Sequence, Tuple
import numpy as np

from .waveform import WaveformSet, extract_edges


def _downsample_xy(t: np.ndarray, y: np.ndarray, max_pts: int = 800) -> Tuple[np.ndarray, np.ndarray]:
    if len(t) <= max_pts:
        return t, y
    idx = np.linspace(0, len(t) - 1, max_pts, dtype=int)
    return t[idx], y[idx]


def _polyline(
    t: np.ndarray,
    y: np.ndarray,
    t0: float,
    t1: float,
    y0: float,
    y1: float,
    x_left: float,
    x_right: float,
    y_top: float,
    y_bot: float,
) -> str:
    t_span = max(t1 - t0, 1e-18)
    y_span = max(y1 - y0, 1e-12)
    pts: List[str] = []
    for ti, yi in zip(t, y):
        px = x_left + (float(ti) - t0) / t_span * (x_right - x_left)
        py = y_bot - (float(yi) - y0) / y_span * (y_bot - y_top)
        pts.append(f"{px:.1f},{py:.1f}")
    return " ".join(pts)


def render_waveform_comparison_svg(
    title: str,
    ref_wf: WaveformSet,
    dut_wf: WaveformSet,
    signals: Sequence[str],
    out_path: str | Path,
    t_start: Optional[float] = None,
    t_end: Optional[float] = None,
    include_inst_freq_for: Optional[str] = None,
    threshold_hi: float = 1.0,
    threshold_lo: float = 0.8,
) -> Path:
    """Render an overlaid SPICE (blue) vs RNM (orange dashed) multi-panel SVG plot."""
    ref_s = ref_wf.slice_time(t_start, t_end)
    dut_s = dut_wf.slice_time(t_start, t_end)

    panels: List[Tuple[str, str, Tuple[np.ndarray, np.ndarray], Tuple[np.ndarray, np.ndarray]]] = []
    for sig in signals:
        if sig in ref_s.signals and sig in dut_s.signals:
            panels.append(
                (
                    sig,
                    "V",
                    _downsample_xy(ref_s.time, ref_s.signals[sig]),
                    _downsample_xy(dut_s.time, dut_s.signals[sig]),
                )
            )

    if include_inst_freq_for and include_inst_freq_for in ref_s.signals and include_inst_freq_for in dut_s.signals:
        r_edges, _ = extract_edges(ref_s.time, ref_s.signals[include_inst_freq_for], threshold_hi, threshold_lo)
        d_edges, _ = extract_edges(dut_s.time, dut_s.signals[include_inst_freq_for], threshold_hi, threshold_lo)
        if len(r_edges) >= 2 and len(d_edges) >= 2:
            r_t = 0.5 * (r_edges[:-1] + r_edges[1:])
            r_f = (1.0 / np.diff(r_edges)) / 1e6
            d_t = 0.5 * (d_edges[:-1] + d_edges[1:])
            d_f = (1.0 / np.diff(d_edges)) / 1e6
            panels.append((f"{include_inst_freq_for} inst. freq", "MHz", (r_t, r_f), (d_t, d_f)))

    width = 960
    panel_h = 190
    header_h = 56
    pad_l, pad_r, pad_t, pad_b = 78, 30, 24, 34
    total_h = header_h + max(len(panels), 1) * panel_h + 20

    t0 = min(float(ref_s.time[0]), float(dut_s.time[0]))
    t1 = max(float(ref_s.time[-1]), float(dut_s.time[-1]))
    # Pick engineering time unit
    t_scale, t_unit = (1e9, "ns") if t1 < 1e-5 else ((1e6, "us") if t1 < 1e-2 else (1.0, "s"))

    lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{total_h}" viewBox="0 0 {width} {total_h}">',
        '<rect width="100%" height="100%" fill="#0f172a"/>',
        f'<text x="24" y="30" fill="#f8fafc" font-family="monospace" font-size="16" font-weight="bold">{escape(title)}</text>',
        '<line x1="650" y1="24" x2="682" y2="24" stroke="#38bdf8" stroke-width="2.5"/>',
        '<text x="690" y="28" fill="#cbd5e1" font-family="monospace" font-size="12">SPICE (ngspice)</text>',
        '<line x1="815" y1="24" x2="847" y2="24" stroke="#fb923c" stroke-width="2.2" stroke-dasharray="6,3"/>',
        '<text x="855" y="28" fill="#cbd5e1" font-family="monospace" font-size="12">RNM (Verilator)</text>',
    ]

    for idx, (label, unit, (rt, ry), (dt, dy)) in enumerate(panels):
        y_base = header_h + idx * panel_h
        y_top = y_base + pad_t
        y_bot = y_base + panel_h - pad_b
        x_left = pad_l
        x_right = width - pad_r

        all_y = np.concatenate([ry, dy]) if len(ry) and len(dy) else np.array([0.0, 1.0])
        y_min = float(np.min(all_y))
        y_max = float(np.max(all_y))
        margin = max(0.08 * (y_max - y_min), 0.05)
        y0 = y_min - margin
        y1 = y_max + margin

        lines.append(
            f'<rect x="{x_left}" y="{y_top}" width="{x_right - x_left}" height="{y_bot - y_top}" '
            'fill="#1e293b" stroke="#334155" stroke-width="1"/>'
        )
        # Grid lines
        for g in range(5):
            gy = y_top + g * (y_bot - y_top) / 4.0
            gv = y1 - g * (y1 - y0) / 4.0
            lines.append(f'<line x1="{x_left}" y1="{gy:.1f}" x2="{x_right}" y2="{gy:.1f}" stroke="#334155" stroke-width="0.6"/>')
            lines.append(
                f'<text x="{x_left - 8}" y="{gy + 4:.1f}" text-anchor="end" fill="#94a3b8" '
                f'font-family="monospace" font-size="10">{gv:.2f}</text>'
            )
        for g in range(6):
            gx = x_left + g * (x_right - x_left) / 5.0
            tv = (t0 + g * (t1 - t0) / 5.0) * t_scale
            lines.append(f'<line x1="{gx:.1f}" y1="{y_top}" x2="{gx:.1f}" y2="{y_bot}" stroke="#334155" stroke-width="0.6"/>')
            lines.append(
                f'<text x="{gx:.1f}" y="{y_bot + 16}" text-anchor="middle" fill="#94a3b8" '
                f'font-family="monospace" font-size="10">{tv:.1f}{t_unit}</text>'
            )

        lines.append(
            f'<text x="{x_left + 8}" y="{y_top - 7}" fill="#e2e8f0" font-family="monospace" font-size="12">'
            f'{escape(label)} ({escape(unit)})</text>'
        )

        ref_pts = _polyline(rt, ry, t0, t1, y0, y1, x_left, x_right, y_top, y_bot)
        dut_pts = _polyline(dt, dy, t0, t1, y0, y1, x_left, x_right, y_top, y_bot)
        lines.append(f'<polyline fill="none" stroke="#38bdf8" stroke-width="1.8" points="{ref_pts}"/>')
        lines.append(f'<polyline fill="none" stroke="#fb923c" stroke-width="1.6" stroke-dasharray="5,3" points="{dut_pts}"/>')

    lines.append("</svg>")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
