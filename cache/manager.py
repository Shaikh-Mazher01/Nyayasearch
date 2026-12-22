"""One object that owns every cache and decides what may be cached.

Modes:   off  - nothing is cached (use this for honest latency numbers)
         llm  - LLM calls + re-rank scores are cached (safe: keyed by the full prompt)
         full - llm + exact response cache + semantic cache

Safety gates for storing a whole response (exact and semantic):
  * the route must have produced a grounded answer (valid citations, no error/fallback flags)
  * the semantic cache additionally needs: situational route, NO section reference in the question, same language,
    same scope (pipeline config + model names + corpus version). "Section 318" and "section 319" look alike to an
    embedding model, so a question that names a section never goes through the semantic cache.
"""
import re
from pathlib import Path

from app.config import Settings
from cache.kv import KVCache
from cache.semantic import SemanticCache
from enhancement.citation_normaliser import normalise_citations

MODES = ("off", "llm", "full")
SCHEMA = 4                       # bump to invalidate every stored response after a change of the cached format
NOT_CACHEABLE_FLAGS = {"llm_error", "no_citation", "no_context", "generation_skipped", "dense_unavailable",
                       "translation_failed", "invalid_citation_removed", "ungrounded_section_mention",
                       "abstained_unsupported", "claim_removed_unsupported", "claim_removed_uncited"}


def normalise_question(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


class CacheManager:
    def __init__(self, kv: KVCache, semantic: SemanticCache | None, mode: str = "full"):
        self.kv, self.semantic = kv, semantic
        self.mode = "off"
        self.set_mode(mode)

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"cache mode must be one of {MODES}")
        self.mode = mode
        self.kv.enabled = mode != "off"          # LLM + re-rank caches follow this switch

    @property
    def response_enabled(self) -> bool:
        return self.mode == "full"

    # ---- scope -------------------------------------------------------------------
    def scope(self, cfg, filters, settings: Settings, docstore, legal_digest: str = "") -> str:
        corpus = docstore.fingerprint() if hasattr(docstore, "fingerprint") else \
            (len(docstore), sum(len(s.text) for s in docstore.all()))
        return KVCache.key("scope", SCHEMA, cfg.model_dump(), filters or {}, settings.groq_model_fast,
                           settings.groq_model_answer, corpus, legal_digest)

    # ---- gates -------------------------------------------------------------------
    @staticmethod
    def cacheable(result, cfg) -> bool:
        return bool(cfg.generate_answer and result.route in ("lookup", "mapping", "situational")
                    and result.citations and not (NOT_CACHEABLE_FLAGS & set(result.flags)))

    @staticmethod
    def semantic_allowed(question: str, route: str | None = None) -> bool:
        if route is not None and route != "situational":
            return False
        return not normalise_citations(question).refs

    # ---- exact response cache ----------------------------------------------------
    def get_exact(self, question: str, scope: str):
        if not self.response_enabled:
            return None
        return self.kv.get(KVCache.key("resp", normalise_question(question), scope))

    def put_exact(self, question: str, scope: str, payload: dict) -> None:
        if self.response_enabled:
            self.kv.set(KVCache.key("resp", normalise_question(question), scope), payload)

    # ---- semantic response cache -------------------------------------------------
    def get_semantic(self, question: str, scope: str, language: str):
        if not (self.response_enabled and self.semantic is not None and self.semantic_allowed(question)):
            return None
        return self.semantic.lookup(normalise_question(question), f"{scope}:{language}")

    def put_semantic(self, question: str, scope: str, language: str, route: str, payload: dict) -> None:
        if self.response_enabled and self.semantic is not None and self.semantic_allowed(question, route):
            self.semantic.add(normalise_question(question), f"{scope}:{language}", payload)

    def stats(self) -> dict:
        out = {"mode": self.mode, "kv": self.kv.stats()}
        if self.semantic is not None:
            out["semantic"] = {"backend": self.semantic.backend, "entries": len(self.semantic),
                               "hits": self.semantic.hits, "misses": self.semantic.misses}
        return out


def build_cache(settings: Settings, embedder=None, path: Path | None = None) -> CacheManager:
    """Creates the caches under data/cache/ (gitignored)."""
    base = path or settings.cache_dir
    ttl = settings.cache_ttl_hours * 3600 if settings.cache_ttl_hours else None
    kv = KVCache(base / "kv.sqlite", ttl_s=ttl)
    if settings.semantic_cache_backend == "embedding" and embedder is not None:
        semantic = SemanticCache(base / "semantic.sqlite", settings.semantic_cache_threshold, embedder)
    else:
        semantic = SemanticCache(base / "semantic_lexical.sqlite", settings.lexical_cache_threshold, None)
    return CacheManager(kv, semantic, settings.cache_mode)
