"""POST /ingest (admin only): upload a new Act PDF -> parse sections -> add to BM25 and Pinecone."""
import asyncio
import io
import logging
import re
import shutil
import threading
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from app.schemas import IngestResponse
from app.security import require_admin
from guardrails.context_guard import scan_untrusted
from ingestion.acts_registry import ActSpec
from ingestion.pdf_reader import read_pdf
from ingestion.section_parser import find_missing, parse_act
from ingestion.text_clean import clean_sections

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin)])
log = logging.getLogger("ingest")
_INGEST_LOCK = threading.Lock()          # one ingest at a time: parse, docstore write and vector upsert must not interleave


MAX_PAGES = 1500


def _validate_pdf(content: bytes) -> None:
    """Magic bytes + page cap before anything is written or parsed."""
    if not content.startswith(b"%PDF-"):
        raise HTTPException(400, "File is not a PDF (missing %PDF- header)")
    import pdfplumber
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise HTTPException(413, f"PDF has more than {MAX_PAGES} pages")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "PDF could not be opened")


def _ingest_sync(services, content: bytes, spec: ActSpec, replace: bool = False) -> IngestResponse:
    if not _INGEST_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Another ingest is already running. Try again when it has finished.")
    try:
        return _ingest_locked(services, content, spec, replace)
    finally:
        _INGEST_LOCK.release()


def _ingest_locked(services, content: bytes, spec: ActSpec, replace: bool = False) -> IngestResponse:
    settings = services.settings
    _validate_pdf(content)
    existing = [s for s in services.docstore.all() if s.short == spec.short]
    if existing and not replace:
        raise HTTPException(409, f"{spec.short} is already indexed ({len(existing)} sections). "
                                 "Re-send with replace=true to overwrite it; a backup is written first.")
    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = settings.raw_dir / spec.filename
    pdf_path.write_bytes(content)

    raw, clean = read_pdf(pdf_path, settings.processed_dir / "cache")
    sections = parse_act(raw, clean, spec)
    if not sections:
        raise HTTPException(422, "No sections could be parsed. Check the 'style' field and the PDF layout.")
    missing = find_missing(sections, spec)

    clean_sections(sections)
    quarantined = [x.id for x in sections if scan_untrusted(x.text) or scan_untrusted(x.title)]
    sections = [x for x in sections if x.id not in set(quarantined)]
    services.mapper.annotate(sections)
    backup = None
    if settings.sections_path.exists():
        bdir = settings.processed_dir / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        backup = str(bdir / f"sections-{time.strftime('%Y%m%d-%H%M%S')}.jsonl")
        shutil.copy2(settings.sections_path, backup)
    if replace:
        services.docstore.remove_act(spec.short)
    services.docstore.add_many(sections)
    services.docstore.save(settings.sections_path)
    services.rebuild_bm25()

    vectors = 0
    dense = services.retriever.dense
    if dense is not None:
        try:
            dense.ensure_index()
            if replace and hasattr(dense, "delete_act"):
                dense.delete_act(spec.short)            # old vectors would otherwise keep matching the OLD text
            vectors = dense.upsert_sections(sections)
        except Exception as exc:                        # keep text and vectors in step: undo the text change
            log.error("vector indexing failed, rolling back %s: %s", spec.short, exc)
            services.docstore.remove_act(spec.short)
            services.docstore.add_many(existing)
            services.docstore.save(settings.sections_path)
            services.rebuild_bm25()
            raise HTTPException(502, "Vector indexing failed; the previous index was restored. Check the vector store "
                                     "and try again.") from exc
    return IngestResponse(short=spec.short, sections=len(sections), missing_sections=missing, vectors_indexed=vectors,
                          quarantined=quarantined, backup=backup)


@router.post("/ingest", response_model=IngestResponse)
async def ingest(
    request: Request,
    file: UploadFile = File(..., description="Act PDF"),
    short: str = Form(..., description="Short name used in ids, e.g. BSA"),
    act_name: str = Form(...),
    year: int = Form(...),
    style: str = Form("indiacode", description="indiacode | model_law"),
    expected_max: int | None = Form(None, description="Highest section number, to detect parsing misses"),
    replace: bool = Form(False, description="Required to overwrite an Act that is already indexed"),
) -> IngestResponse:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a .pdf file")
    if not re.fullmatch(r"[A-Za-z]{2,8}", short):
        raise HTTPException(400, "short must be 2-8 letters")
    if style not in ("indiacode", "model_law"):
        raise HTTPException(400, "style must be 'indiacode' or 'model_law'")
    short = short.upper()
    spec = ActSpec(short, act_name, year, f"{short.lower()}_{year}.pdf", style, expected_max)
    return await asyncio.to_thread(_ingest_sync, request.app.state.services, await file.read(), spec, replace)
