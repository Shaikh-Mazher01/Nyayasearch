"""Command line ingestion:  python -m ingestion.run_ingest [--acts BNS RTI] [--parse-only]

  PDFs in data/raw  ->  parse sections  ->  data/processed/sections.jsonl
                    ->  (unless --parse-only) embed and upsert to Pinecone (or write the local index if VECTOR_BACKEND=local)
"""
import argparse
import json
import logging
from pathlib import Path

from ingestion.acts_registry import ACTS
from ingestion.models import Section
from ingestion.pdf_reader import read_pdf
from ingestion.section_parser import find_missing, parse_act
from ingestion.text_clean import clean_sections

log = logging.getLogger("ingestion")


def parse_all(raw_dir: Path, cache_dir: Path, shorts: list[str]) -> list[Section]:
    sections: list[Section] = []
    for short in shorts:
        spec = ACTS[short]
        pdf = raw_dir / spec.filename
        if not pdf.exists():
            log.warning("%s: %s not found in %s - skipped", short, spec.filename, raw_dir)
            continue
        raw, clean = read_pdf(pdf, cache_dir)
        found = parse_act(raw, clean, spec)
        missing = find_missing(found, spec)
        status = "OK" if not missing else f"MISSING {len(missing)}: {missing[:15]}"
        print(f"{short:5s} {len(found):4d} sections   {status}")
        sections += found
    return sections


def write_jsonl(sections: list[Section], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for s in sections:
            f.write(s.model_dump_json() + "\n")


def main() -> None:
    from app.config import get_settings   # imported here so parsing works without API keys

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--acts", nargs="*", default=list(ACTS), help="short names, e.g. BNS RTI")
    ap.add_argument("--parse-only", action="store_true", help="skip embeddings / Pinecone / local index")
    args = ap.parse_args()

    settings = get_settings()
    new = parse_all(settings.raw_dir, settings.processed_dir / "cache", [a.upper() for a in args.acts])

    # keep sections of Acts we did not re-parse this time
    out = settings.processed_dir / "sections.jsonl"
    keep: list[Section] = []
    if out.exists():
        redone = {s.short for s in new}
        keep = [Section(**json.loads(l)) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
        keep = [s for s in keep if s.short not in redone]
    everything = keep + new
    print(f"text cleanup: repaired {clean_sections(everything)} words with stray capital letters")

    # add "old_equivalent_section" (e.g. IPC 420) using the mapping table
    from enhancement.section_mapper import SectionMapper
    SectionMapper.load(settings.mapping_path).annotate(everything)

    write_jsonl(everything, out)
    print(f"wrote {len(everything)} sections -> {out}")

    if not args.parse_only:
        from retrieval.indexing import build_indexes
        build_indexes(settings, everything)


if __name__ == "__main__":
    main()
