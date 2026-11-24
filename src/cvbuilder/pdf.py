"""PDF conversion and page counting through LibreOffice (optional dependency)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile


def soffice_path() -> str | None:
    """Return the LibreOffice executable, or None if it is not installed."""
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    for path in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ):
        if os.path.exists(path):
            return path
    return None


def to_pdf(docx_path: str, outdir: str | None = None) -> str | None:
    """Convert a .docx to PDF. Returns the PDF path, or None if LibreOffice is missing."""
    exe = soffice_path()
    if not exe:
        return None
    outdir = outdir or os.path.dirname(os.path.abspath(docx_path))
    subprocess.run(
        [exe, "--headless", "--convert-to", "pdf", "--outdir", outdir, docx_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=180,
        check=False,
    )
    pdf = os.path.join(outdir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
    return pdf if os.path.exists(pdf) else None


def pdf_pages(pdf_path: str) -> int | None:
    """Count pages in a PDF using pypdf if available, falling back to pdfinfo."""
    try:
        from pypdf import PdfReader

        return len(PdfReader(pdf_path).pages)
    except ImportError:
        pass
    if shutil.which("pdfinfo"):
        out = subprocess.run(["pdfinfo", pdf_path], capture_output=True, text=True, check=False).stdout
        m = re.search(r"Pages:\s+(\d+)", out)
        return int(m.group(1)) if m else None
    return None


def page_count(docx_path: str) -> int | None:
    """Page count of a .docx as LibreOffice lays it out, or None if it cannot be measured."""
    tmp = tempfile.mkdtemp(prefix="cvbuilder_")
    pdf = to_pdf(docx_path, tmp)
    return pdf_pages(pdf) if pdf else None
