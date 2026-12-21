"""Step 1 of ingestion: PDF -> clean text.

Reading a PDF with pdfplumber is slow (BNS takes ~20 s), so the raw text is cached
in data/processed/cache/ and re-used next time.
"""
import re
from pathlib import Path

import pdfplumber

# India Code PDFs have a diagonal "IndiaCode" watermark. pdfplumber returns it as
# single letters on separate lines (e, d, o, C, a, i, d, n, I) - we drop those lines.
WATERMARK_LETTERS = set("IndiaCode")
JUNK_LINES = {"IndiaCode", "WWW.LIVELAW.IN"}


def extract_raw_text(pdf_path: Path) -> str:
    with pdfplumber.open(pdf_path) as pdf:
        return "\n".join((page.extract_text() or "") for page in pdf.pages)


def clean_text(raw: str) -> str:
    """Remove watermark letters, page numbers and page footers. Keeps everything else."""
    kept = []
    for line in raw.splitlines():
        s = line.strip()
        if len(s) == 1 and s in WATERMARK_LETTERS:      # watermark letter
            continue
        if s in JUNK_LINES:
            continue
        if re.fullmatch(r"\d{1,3}", s):                 # lone page number
            continue
        if re.fullmatch(r"Page \d+ of \d+", s):         # "Page 7 of 28"
            continue
        kept.append(line)
    return "\n".join(kept)


def read_pdf(pdf_path: Path, cache_dir: Path) -> tuple[str, str]:
    """Returns (raw_text, clean_text). Uses the cache when it is newer than the PDF."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / f"{pdf_path.stem}.raw.txt"
    if cache.exists() and cache.stat().st_mtime >= pdf_path.stat().st_mtime:
        raw = cache.read_text(encoding="utf-8")
    else:
        raw = extract_raw_text(pdf_path)
        cache.write_text(raw, encoding="utf-8")
    return raw, clean_text(raw)
