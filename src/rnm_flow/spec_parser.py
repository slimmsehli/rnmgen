"""Specification (PDF/Markdown/Text) and SPICE netlist intake parser."""

from __future__ import annotations

import re
import shutil
import subprocess
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class SpiceSubckt:
    name: str
    ports: List[str]
    params: Dict[str, str] = field(default_factory=dict)
    devices: List[str] = field(default_factory=list)


@dataclass
class SpiceNetlistInfo:
    path: str
    title: str
    subckts: List[SpiceSubckt]
    models: List[str]
    global_params: Dict[str, str]


def _extract_pdf_text_builtin(pdf_path: Path) -> str:
    """Zero-dependency PDF text extractor supporting uncompressed & FlateDecode streams."""
    data = pdf_path.read_bytes()
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, flags=re.DOTALL)
    extracted_chunks: List[str] = []

    for raw in streams:
        decoded = raw
        try:
            decoded = zlib.decompress(raw)
        except zlib.error:
            pass
        text_stream = decoded.decode("latin-1", errors="ignore")
        # Extract literal strings inside Tj / TJ text operators
        lines: List[str] = []
        for match in re.finditer(r"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj|\[(.*?)\]\s*TJ", text_stream, flags=re.DOTALL):
            if match.group(1) is not None:
                s = match.group(1)
            else:
                parts = re.findall(r"\(([^()\\]*(?:\\.[^()\\]*)*)\)", match.group(2) or "")
                s = "".join(parts)
            s = s.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
            if s.strip():
                lines.append(s)
        if lines:
            extracted_chunks.append("\n".join(lines))

    return "\n\n".join(extracted_chunks).strip()


def extract_spec_text(spec_path: str | Path) -> Dict[str, Any]:
    """Extract text from a PDF, Markdown, or plain-text specification file."""
    p = Path(spec_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"Spec file not found: {p}")

    suffix = p.suffix.lower()
    extractor = "plain"
    text = ""

    if suffix == ".pdf":
        # 1. Try pypdf if available
        try:
            import pypdf  # type: ignore

            reader = pypdf.PdfReader(str(p))
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
            extractor = "pypdf"
        except Exception:
            text = ""

        # 2. Try pdftotext if available
        if not text and shutil.which("pdftotext"):
            res = subprocess.run(
                ["pdftotext", str(p), "-"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                text = res.stdout.strip()
                extractor = "pdftotext"

        # 3. Built-in pure-Python stream parser
        if not text:
            text = _extract_pdf_text_builtin(p)
            extractor = "builtin_pdf_parser"
    else:
        text = p.read_text(encoding="utf-8")
        extractor = "plain_text"

    return {
        "path": str(p),
        "format": suffix.lstrip(".") or "txt",
        "extractor": extractor,
        "char_count": len(text),
        "text": text,
    }


def parse_spice_netlist(netlist_path: str | Path) -> SpiceNetlistInfo:
    """Parse a SPICE netlist to extract subcircuits, pins, models, and .param entries."""
    p = Path(netlist_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"SPICE netlist not found: {p}")

    raw_lines = p.read_text(encoding="utf-8").splitlines()
    # Join SPICE continuation lines starting with '+'
    lines: List[str] = []
    for raw in raw_lines:
        stripped = raw.strip()
        if stripped.startswith("+") and lines:
            lines[-1] = lines[-1] + " " + stripped[1:].strip()
        else:
            lines.append(stripped)

    title = lines[0] if lines else ""
    subckts: List[SpiceSubckt] = []
    models: List[str] = []
    global_params: Dict[str, str] = {}
    current: Optional[SpiceSubckt] = None

    for line in lines[1:]:
        if not line or line.startswith("*"):
            continue
        low = line.lower()

        if low.startswith(".subckt"):
            tokens = line.split()
            name = tokens[1]
            ports: List[str] = []
            params: Dict[str, str] = {}
            for tok in tokens[2:]:
                if tok.lower() == "params:":
                    continue
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    params[k] = v
                else:
                    ports.append(tok)
            current = SpiceSubckt(name=name, ports=ports, params=params)
            subckts.append(current)
        elif low.startswith(".ends"):
            current = None
        elif low.startswith(".model"):
            tokens = line.split()
            if len(tokens) >= 3:
                models.append(f"{tokens[1]} ({tokens[2]})")
        elif low.startswith(".param"):
            for k, v in re.findall(r"([A-Za-z_]\w*)\s*=\s*([^\s]+)", line[6:]):
                global_params[k] = v
        elif current is not None and not low.startswith("."):
            current.devices.append(line.split()[0])

    return SpiceNetlistInfo(
        path=str(p),
        title=title,
        subckts=subckts,
        models=models,
        global_params=global_params,
    )
