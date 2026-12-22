"""NyayaPipeline = the compiled LangGraph + everything around it:
  * a fresh run_id for every request (returned to the client so /feedback can find the trace)
  * LangSmith tags + metadata on the root run (route, language, flags ...)
  * metrics, timing, and error handling
  * a streaming version that emits Server-Sent-Event style dicts
"""
import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import AsyncIterator

from app.config import PipelineConfig
from cache.manager import CacheManager
from enhancement.hinglish import detect_language
from graph.builder import build_graph
from graph.nodes import GraphDeps
from guardrails.input_guard import mask_pii
from observability.metrics import Metrics
from observability.tracing import tag_current_run, traced


@dataclass
class AskResult:
    answer: str
    citations: list[dict]
    run_id: str
    route: str
    language: str
    flags: list[str]
    latency_ms: float
    debug: dict | None = None
    timings: dict = field(default_factory=dict)


def _trace_summary(final: dict) -> tuple[list[str], dict]:
    """Tags and metadata we attach to the root LangSmith run, so traces are easy to filter."""
    flags = sorted(set(final.get("flags", [])))
    refs = [f"{r['act']}-{r['section']}" for r in final.get("refs", [])]
    tags = [f"route:{final.get('route', '?')}", f"lang:{final.get('language', '?')}"]
    tags += [f"flag:{f}" for f in flags]
    if "llm_error" in flags:
        tags.append("status:degraded")      # the graph finished, but the user got the "service unavailable" text
    meta = {
        "route": final.get("route"), "route_reason": final.get("route_reason"),
        "language": final.get("language"), "num_citations": len(final.get("cited_ids", [])),
        "zero_citations": len(final.get("cited_ids", [])) == 0 and final.get("route") != "refused",
        "flags": flags, "detected_refs": refs, "num_queries": len(final.get("queries", [])),
        "corrective_retry": "corrective_retry" in flags, "top_rerank_score": final.get("top_score"),
        "degraded": "llm_error" in flags,
    }
    return tags, meta


async def _with_deadline(agen, deadline: float | None):
    """Iterates an async generator under one overall time budget. Works on Python 3.10+ (`asyncio.timeout` needs 3.11):
    each step waits at most the time that is left, and raises asyncio.TimeoutError when the budget is used up."""
    loop = asyncio.get_running_loop()
    end = loop.time() + deadline if deadline else None
    it = agen.__aiter__()
    try:
        while True:
            remaining = None if end is None else end - loop.time()
            if remaining is not None and remaining <= 0:
                raise asyncio.TimeoutError
            try:
                item = await asyncio.wait_for(it.__anext__(), remaining)
            except StopAsyncIteration:
                return
            yield item
    finally:
        aclose = getattr(it, "aclose", None)
        if aclose:
            await aclose()


@traced("nyayasearch_ask")
async def _run_graph(graph, state: dict) -> dict:
    final = await graph.ainvoke(state)
    tags, meta = _trace_summary(final)
    tag_current_run(tags, meta)
    return final


@traced("nyayasearch_ask_stream")
async def _stream_graph(graph, state: dict) -> AsyncIterator[dict]:
    final: dict = {}
    async for mode, data in graph.astream(state, stream_mode=["updates", "messages", "values"]):
        if mode == "updates":
            for node in data:
                yield {"type": "step", "node": node}
        elif mode == "messages":
            chunk, meta = data
            if meta.get("langgraph_node") == "generate" and chunk.content:
                yield {"type": "token", "text": chunk.content}
        else:
            final = data                      # "values" = the full state after each step; the last one wins
    tags, meta = _trace_summary(final)
    tag_current_run(tags, meta)
    yield {"type": "state", "state": final}


class NyayaPipeline:
    def __init__(self, deps: GraphDeps, base_config: PipelineConfig | None = None,
                 metrics: Metrics | None = None, allow_overrides: bool = False,
                 cache: CacheManager | None = None):
        self.deps = deps
        self.cache = cache
        self.graph = build_graph(deps)
        self.base_config = base_config or PipelineConfig()
        self.metrics = metrics
        self.allow_overrides = allow_overrides

    # ---- helpers ------------------------------------------------------------------
    def _config(self, overrides: dict | None) -> PipelineConfig:
        if overrides and self.allow_overrides:
            return self.base_config.model_copy(update=overrides)
        return self.base_config

    def _prepare(self, question, session_id, filters, overrides):
        run_id = uuid.uuid4()
        masked, _ = mask_pii(question)              # PII never reaches the trace or the LLM
        cfg = self._config(overrides)
        state = {"question": masked, "session_id": session_id, "filters": filters, "cfg": cfg.model_dump(),
                 "flags": [], "retries": 0}
        extra = {"run_id": run_id, "tags": ["nyayasearch", self.deps.settings.app_env],
                 "metadata": {"session_id": session_id, "app_version": self.deps.settings.app_version,
                              "pipeline_config": cfg.model_dump()}}
        return run_id, state, extra

    def _result(self, final: dict, run_id, started: float, debug: bool) -> AskResult:
        latency = round((time.perf_counter() - started) * 1000, 1)
        flags = sorted(set(final.get("flags", [])))
        result = AskResult(
            answer=final.get("answer", ""), citations=final.get("citations", []), run_id=str(run_id),
            route=final.get("route", "situational"), language=final.get("language", "en"),
            flags=flags, latency_ms=latency, timings=final.get("timings", {}),
            debug=None,
        )
        if debug:
            result.debug = {
                "route_reason": final.get("route_reason"), "english_question": final.get("english_question"),
                "normalised_question": final.get("normalised_question"), "refs": final.get("refs"),
                "mapped_refs": final.get("mapped_refs"), "mapped_notes": final.get("mapped_notes"),
                "context_ids": final.get("context_ids"), "timings_ms": final.get("timings"),
                **(final.get("debug") or {}),
            }
        if self.metrics:
            self.metrics.record(result.route, result.language, latency, len(result.citations), flags)
        return result

    def _deadline_result(self, state: dict, run_id, started: float) -> AskResult:
        from guardrails.output_guard import DISCLAIMER
        latency = round((time.perf_counter() - started) * 1000, 1)
        lang = detect_language(state.get("question", ""))
        lang = lang if lang in DISCLAIMER else "en"
        text = ("This request took longer than the allowed time and was cancelled, so no answer is shown rather than "
                "a partial one. Please try again or ask a narrower question.")
        flags = ["deadline_exceeded", "status:degraded"]
        if self.metrics:
            self.metrics.record("situational", lang, latency, 0, flags)
        return AskResult(answer=f"{text}\n\n{DISCLAIMER[lang]}", citations=[], run_id=str(run_id), route="situational",
                         language=lang, flags=flags, latency_ms=latency)

    # ---- response cache -----------------------------------------------------------
    def _cache_get(self, question: str, cfg: PipelineConfig, filters):
        """Returns (payload, kind, similarity, scope) - payload is None on a miss."""
        if not (self.cache and self.cache.response_enabled and cfg.generate_answer):
            return None, None, None, None
        masked, _ = mask_pii(question)
        scope = self.cache.scope(cfg, filters, self.deps.settings, self.deps.docstore, self.deps.legal_digest)
        payload = self.cache.get_exact(masked, scope)
        if payload is not None:
            return payload, "cache_hit", 1.0, scope
        found = self.cache.get_semantic(masked, scope, detect_language(masked))
        if found is not None:
            return found[0], "cache_hit_semantic", found[1], scope
        return None, None, None, scope

    def _cache_put(self, question: str, cfg: PipelineConfig, filters, scope: str | None, result: AskResult) -> None:
        if not (self.cache and self.cache.response_enabled and scope and CacheManager.cacheable(result, cfg)):
            return
        masked, _ = mask_pii(question)
        payload = {"answer": result.answer, "citations": result.citations, "route": result.route,
                   "language": result.language, "flags": result.flags,
                   "context_ids": (result.debug or {}).get("context_ids") or [c["id"] for c in result.citations]}
        self.cache.put_exact(masked, scope, payload)
        self.cache.put_semantic(masked, scope, result.language, result.route, payload)

    def _from_cache(self, payload: dict, kind: str, similarity: float, started: float, debug: bool) -> AskResult:
        latency = round((time.perf_counter() - started) * 1000, 1)
        flags = sorted(set(payload["flags"]) | {kind})
        result = AskResult(
            answer=payload["answer"], citations=payload["citations"], run_id=str(uuid.uuid4()), route=payload["route"],
            language=payload["language"], flags=flags, latency_ms=latency, timings={"cache": latency},
            debug={"context_ids": payload.get("context_ids"), "cache": kind, "cache_similarity": round(similarity, 4)}
            if debug else None)
        if self.metrics:
            self.metrics.record(result.route, result.language, latency, len(result.citations), flags)
        return result

    # ---- public API ---------------------------------------------------------------
    async def ask(self, question: str, *, session_id: str | None = None, filters: dict | None = None,
                  config_overrides: dict | None = None, debug: bool = False, use_cache: bool = True) -> AskResult:
        started = time.perf_counter()
        cfg = self._config(config_overrides)
        # cache lookups embed the question (CPU work): keep them off the event loop
        payload, kind, similarity, scope = await asyncio.to_thread(self._cache_get, question, cfg, filters) \
            if use_cache else (None, None, None, None)
        if payload is not None:
            return self._from_cache(payload, kind, similarity, started, debug)
        run_id, state, extra = self._prepare(question, session_id, filters, config_overrides)
        try:
            deadline = getattr(self.deps.settings, "request_deadline_s", 0) or None
            final = await asyncio.wait_for(_run_graph(self.graph, state, langsmith_extra=extra), deadline)
        except asyncio.TimeoutError:
            return self._deadline_result(state, run_id, started)
        except Exception:
            if self.metrics:
                self.metrics.record_error()
            raise
        result = self._result(final, run_id, started, debug=True)       # debug data is needed to store context_ids
        await asyncio.to_thread(self._cache_put, question, cfg, filters, scope, result)
        if not debug:
            result.debug = None
        return result

    async def ask_stream(self, question: str, *, session_id: str | None = None, filters: dict | None = None,
                         config_overrides: dict | None = None, debug: bool = False,
                         use_cache: bool = True) -> AsyncIterator[dict]:
        """Yields: meta -> step* -> [token* only when STREAM_DRAFT_TOKENS=true] -> final.  The final event holds the
        GUARDED answer. Draft tokens (marked "draft": true) have NOT been through the output guard or the claim
        check, so they are off by default: a user should never read an unchecked legal answer."""
        started = time.perf_counter()
        cfg = self._config(config_overrides)
        payload, kind, similarity, scope = await asyncio.to_thread(self._cache_get, question, cfg, filters) \
            if use_cache else (None, None, None, None)
        if payload is not None:                                           # cached answer: no streaming needed
            hit = self._from_cache(payload, kind, similarity, started, debug)
            yield {"type": "meta", "run_id": hit.run_id}
            yield {"type": "final", "answer": hit.answer, "citations": hit.citations, "route": hit.route,
                   "language": hit.language, "flags": hit.flags, "run_id": hit.run_id,
                   "latency_ms": hit.latency_ms, "debug": hit.debug}
            return
        run_id, state, extra = self._prepare(question, session_id, filters, config_overrides)
        yield {"type": "meta", "run_id": str(run_id)}
        final: dict = {}
        deadline = getattr(self.deps.settings, "request_deadline_s", 0) or None
        drafts = getattr(self.deps.settings, "stream_draft_tokens", False)
        try:
            async for event in _with_deadline(_stream_graph(self.graph, state, langsmith_extra=extra), deadline):
                if event["type"] == "state":
                    final = event["state"]
                elif event["type"] == "token":
                    if drafts:
                        yield {**event, "draft": True}
                else:
                    yield event
        except asyncio.TimeoutError:
            result = self._deadline_result(state, run_id, started)
            yield {"type": "final", "answer": result.answer, "citations": [], "route": result.route,
                   "language": result.language, "flags": result.flags, "run_id": result.run_id,
                   "latency_ms": result.latency_ms, "debug": None}
            return
        except Exception:
            if self.metrics:
                self.metrics.record_error()
            yield {"type": "error", "message": "Something went wrong. Please try again."}
            return
        result = self._result(final, run_id, started, debug=True)
        await asyncio.to_thread(self._cache_put, question, cfg, filters, scope, result)
        if not debug:
            result.debug = None
        yield {"type": "final", "answer": result.answer, "citations": result.citations, "route": result.route,
               "language": result.language, "flags": result.flags, "run_id": result.run_id,
               "latency_ms": result.latency_ms, "debug": result.debug}
