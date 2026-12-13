#!/usr/bin/env python3
"""Generate a standard PDF 1.4 engineering specification for the ring_vco IP block.

Uses only the Python standard library so the repository has zero heavy PDF-generation
dependencies while producing a genuine PDF readable by any viewer and by pypdf/pdftotext.
"""

from __future__ import annotations

from pathlib import Path
from typing import List


SPEC_LINES: List[tuple[str, int, bool]] = [
    ("RING_VCO IP SPECIFICATION - REV 1.0", 16, True),
    ("5-Stage Current-Starved CMOS Ring Oscillator VCO (PLL Building Block)", 11, False),
    (" ", 8, False),
    ("1. OVERVIEW", 12, True),
    ("The ring_vco block is a 5-stage current-starved CMOS ring oscillator intended for", 10, False),
    ("mixed-signal PLL integration in a 1.8V CMOS process. It provides rail-to-rail buffered", 10, False),
    ("clock output (vout) whose oscillation frequency is controlled by analog voltage vctrl", 10, False),
    ("and gated cleanly by digital enable input en.", 10, False),
    (" ", 8, False),
    ("2. PIN INTERFACE (SPICE subckt: ring_vco vctrl en vout vdd vss)", 12, True),
    ("  vctrl | Analog Input  | Real (V) | 0.0V - 1.8V | Frequency control voltage", 9, False),
    ("  en    | Digital Input | Real/Log | 0.0V / 1.8V | Active-high enable (Vth = 0.9V)", 9, False),
    ("  vout  | Mixed Output  | Real (V) | 0.0V - 1.8V | Buffered clock output (0 to VDD)", 9, False),
    ("  vdd   | Power Supply  | Real (V) | 1.8V nom    | Analog supply rail", 9, False),
    ("  vss   | Ground        | Real (V) | 0.0V        | Ground reference", 9, False),
    (" ", 8, False),
    ("3. ELECTRICAL & FUNCTIONAL CHARACTERISTICS (VDD = 1.8V, T = 27C)", 12, True),
    ("  Nominal Supply Voltage (VDD)       : 1.8 V", 9, False),
    ("  Control Voltage Active Range       : 0.60 V to 1.60 V", 9, False),
    ("  Sub-Threshold Cutoff Region        : Vctrl <= 0.45 V (oscillation halted, vout = 0V)", 9, False),
    ("  Tuning Frequency Range             : ~35 MHz (@0.7V) to ~171 MHz (@1.6V)", 9, False),
    ("  Nominal Center Frequency (@1.0V)   : ~117 MHz", 9, False),
    ("  Output Duty Cycle                  : 50% +/- 4%", 9, False),
    ("  Output Voltage Swing               : 0.0 V (LOW) to VDD (HIGH)", 9, False),
    ("  Disabled State (en < 0.9V)         : Oscillation halted cleanly, vout = 0.0 V", 9, False),
    ("  Control Input Bandwidth            : Internal RC pole (~0.4 ns) on bias node", 9, False),
    ("  Dynamic Frequency Stepping         : Phase-continuous transitions on Vctrl steps", 9, False),
    (" ", 8, False),
    ("4. RNM VERIFICATION ACCEPTANCE CRITERIA (SPICE vs Digital SV-RNM)", 12, True),
    ("  [C1] Disabled Steady-State Error   : |Vout_rnm - Vout_spice| <= 50 mV, no glitches", 9, False),
    ("  [C2] Active Frequency Accuracy     : |f_rnm - f_spice| / f_spice <= 2.0% across Vctrl", 9, False),
    ("  [C3] Duty Cycle Accuracy           : |duty_rnm - duty_spice| <= 4.0%", 9, False),
    ("  [C4] Cutoff Behavior               : No oscillation when Vctrl <= 0.45V", 9, False),
    ("  [C5] Portability Requirement       : Must compile under Verilator (real) and map to", 9, False),
    ("                                       IEEE 1800 nettype / wreal via rnm_macros.svh.", 9, False),
]


def _pdf_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf(lines: List[tuple[str, int, bool]]) -> bytes:
    """Build a minimal valid single-page PDF 1.4 document with Helvetica / Courier fonts."""
    content_ops: List[str] = ["BT"]
    y = 750
    for text, size, bold in lines:
        font = "/F2" if bold else "/F1"
        content_ops.append(f"{font} {size} Tf")
        content_ops.append(f"1 0 0 1 54 {y} Tm")
        content_ops.append(f"({_pdf_escape(text)}) Tj")
        y -= int(size * 1.45) + 2
    content_ops.append("ET")
    stream_bytes = ("\n".join(content_ops) + "\n").encode("latin-1")

    objects: List[bytes] = []
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
    objects.append(
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
    )
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n")
    objects.append(b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")
    objects.append(
        f"6 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
        + stream_bytes
        + b"endstream\nendobj\n"
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def main() -> None:
    out_path = Path(__file__).resolve().parent / "ring_vco_spec.pdf"
    out_path.write_bytes(build_pdf(SPEC_LINES))
    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
