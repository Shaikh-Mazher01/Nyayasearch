"""GET /health (liveness + readiness hints) and GET /metrics (admin)."""
from fastapi import APIRouter, Depends, Request

from app.schemas import HealthResponse
from app.security import require_admin

router = APIRouter(tags=["ops"])


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    s = request.app.state.services
    missing = []
    if not s.settings.groq_api_key:
        missing.append("GROQ_API_KEY")
    if s.settings.vector_backend == "pinecone" and not s.settings.pinecone_api_key:
        missing.append("PINECONE_API_KEY")
    if len(s.docstore) == 0:
        missing.append("sections (run ingestion)")
    return HealthResponse(
        status="ok", version=s.settings.app_version, sections_loaded=len(s.docstore), acts=s.docstore.acts(),
        tracing_enabled=s.settings.langsmith_tracing, ready=not missing, missing_config=missing)


@router.get("/metrics", dependencies=[Depends(require_admin)])
async def metrics(request: Request) -> dict:
    """Counts, zero-citation rate, p50/p75/p95/p97 latency, cache hit rate since the process started."""
    services = request.app.state.services
    snapshot = services.metrics.snapshot()
    if services.cache:
        snapshot["cache"] = services.cache.stats()
    return snapshot


@router.get("/health/live")
async def live() -> dict:
    """Liveness: the process is up. Never touches external services."""
    return {"status": "alive"}


@router.get("/health/ready")
async def ready(request: Request):
    """Readiness: local data and configuration only (no paid or external calls). 503 until everything needed is present."""
    from fastapi.responses import JSONResponse
    s = request.app.state.services
    checks = {
        "sections_loaded": len(s.docstore) > 0,
        "statutes_loaded": s.statutes is not None and len(s.statutes) > 0,
        "crosswalk_loaded": s.crosswalk is not None and len(s.crosswalk.entries) > 0,
        "llm_key_configured": bool(s.settings.groq_api_key),
        "dense_backend_configured": s.retriever.dense is not None,
        "admin_key_acceptable": __import__("app.security", fromlist=["x"]).key_is_acceptable(s.settings.admin_api_key),
    }
    required = ("sections_loaded", "statutes_loaded", "crosswalk_loaded", "llm_key_configured")
    ok = all(checks[k] for k in required)
    return JSONResponse({"ready": ok, "checks": checks, "required": list(required)}, status_code=200 if ok else 503)
