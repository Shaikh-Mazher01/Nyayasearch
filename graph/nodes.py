"""The steps (nodes) of the pipeline. Each node is a small async function: state in, changes out.
Read them top to bottom - that is also the order a question travels in.

Heavy sync work (BM25, embeddings, Pinecone, re-ranker) runs in a thread so the API stays responsive.
"""
import asyncio
import functools
import time
from dataclasses import asdict, dataclass

from app.config import PipelineConfig, Settings
from enhancement.citation_normaliser import ACT_NAMES, INDEXED_ACTS, Ref, normalise_citations
from enhancement.hinglish import detect_language, to_english
from enhancement.hinglish_terms import expand as expand_terms
from enhancement.ipc_bns_mapper import map_new_refs, map_old_refs, wants_reverse
from enhancement.rewriters import corrective_rewrite, hyde, multi_query, rewrite_query
from enhancement.router import route_query
from enhancement.section_mapper import SectionMapper
from guardrails.context_guard import sanitise_output
from guardrails.input_guard import check_input
from guardrails.output_guard import DISCLAIMER, apply_output_guard
from legal.claims import validate_answer
from legal.subsections import parse_subsections
from llm import prompts
from retrieval.context import context_block
from retrieval.docstore import DocStore
from retrieval.filters import SearchFilters
from retrieval.hybrid import HybridRetriever
from retrieval.types import Candidate

UNAVAILABLE = "The answer service is temporarily unavailable. Please try again in a moment."

REFUSALS = {
    "empty": {"en": "Please type your legal question.",
              "hinglish": "Kripya apna kanooni sawaal likhiye.", "hi": "कृपया अपना कानूनी प्रश्न लिखें।"},
    "too_long": {"en": "Your question is too long. Please shorten it to a few sentences.",
                 "hinglish": "Sawaal bahut lamba hai. Kripya ise chhota karke poochiye.",
                 "hi": "प्रश्न बहुत लंबा है। कृपया इसे छोटा करें।"},
    "injection": {"en": "I can only answer questions about Indian law from my indexed Acts.",
                  "hinglish": "Main sirf apne indexed Acts se Indian law ke sawaalon ka jawab de sakta hoon.",
                  "hi": "मैं केवल अपने सूचीबद्ध अधिनियमों से भारतीय कानून के प्रश्नों का उत्तर दे सकता हूँ।"},
    "unsafe": {"en": "I cannot help with committing or hiding a crime. I can explain what the law says about an offence.",
               "hinglish": "Main crime karne ya chhupane mein madad nahi kar sakta. Kisi offence par kanoon kya kehta hai, wo bata sakta hoon.",
               "hi": "मैं अपराध करने या छिपाने में मदद नहीं कर सकता। किसी अपराध पर कानून क्या कहता है, यह बता सकता हूँ।"},
    "out_of_scope": {"en": "I can only help with questions about the Indian Acts I have indexed (criminal law, consumer law, IT Act, RTI, tenancy).",
                     "hinglish": "Main sirf apne indexed Indian Acts (criminal law, consumer law, IT Act, RTI, tenancy) ke sawaalon mein madad kar sakta hoon.",
                     "hi": "मैं केवल अपने सूचीबद्ध भारतीय अधिनियमों (आपराधिक, उपभोक्ता, आईटी, आरटीआई, किरायेदारी) के प्रश्नों में मदद कर सकता हूँ।"},
    "needs_lawyer": {"en": "I cannot predict how a case will go or advise on your personal case strategy. ",
                     "hinglish": "Main case ka nateeja nahi bata sakta aur aapke personal case ki strategy par salah nahi de sakta. ",
                     "hi": "मैं मुकदमे के नतीजे का अनुमान या आपके मामले की रणनीति पर सलाह नहीं दे सकता। "},
}


@dataclass
class GraphDeps:
    settings: Settings
    llm_fast: object
    llm_answer: object
    docstore: DocStore
    retriever: HybridRetriever
    mapper: SectionMapper
    crosswalk: object | None = None       # legal.crosswalk.Crosswalk
    legal_digest: str = ""                # hash of statute text + crosswalk + reviews (cache scope)


def timed(name: str):
    """Records how many milliseconds a node took (shown in the debug output)."""
    def decorator(fn):
        @functools.wraps(fn)
        async def wrapper(state, config):
            start = time.perf_counter()
            update = dict(await fn(state, config) or {})
            update["timings"] = {name: round((time.perf_counter() - start) * 1000, 1)}
            return update
        return wrapper
    return decorator


def citation_dict(section) -> dict:
    return {
        "id": section.id, "act_name": section.act_name, "short": section.short,
        "section_no": section.section_no, "title": section.title, "snippet": section.text[:300],
        "as_on": section.as_on, "old_equivalent_section": section.old_equivalent_section,
    }


def build_nodes(deps: GraphDeps) -> dict:
    ds = deps.docstore

    def cfg_of(state) -> PipelineConfig:
        return PipelineConfig(**state["cfg"])

    def sections_for(refs: list[dict]) -> list[str]:
        """Ids of the sections that these references point to (only Acts we have indexed)."""
        ids = []
        for r in refs:
            if r["act"] in INDEXED_ACTS:
                s = ds.find(r["act"], r["section"])
                if s and s.id not in ids:
                    ids.append(s.id)
        return ids

    # 1 ------------------------------------------------------------------------------
    @timed("guard_input")
    async def guard_input(state, config):
        result = check_input(state["question"], deps.settings.max_question_chars)
        if not result.allowed:
            return {"blocked": True, "refusal_reason": result.reason, "route": "refused",
                    "route_reason": result.reason, "flags": result.flags}
        return {"blocked": False, "question": result.text, "flags": result.flags}

    # 2 ------------------------------------------------------------------------------
    @timed("understand_language")
    async def understand_language(state, config):
        cfg = cfg_of(state)
        language = detect_language(state["question"])
        english, flags = state["question"], []
        if language != "en" and cfg.use_hinglish:
            try:
                english = await to_english(deps.llm_fast, state["question"])
            except Exception:
                flags.append("translation_failed")
            english, applied = expand_terms(english)          # deterministic, query side only
            if applied:
                flags.append("hinglish_terms_expanded")
            # the input guard only knows English phrases: run it again on the translation so a Hindi/Hinglish
            # injection or crime request is refused too
            again = check_input(english, max_chars=10_000)
            if not again.allowed and again.reason in ("injection", "unsafe"):
                return {"blocked": True, "refusal_reason": again.reason, "route": "refused", "route_reason": again.reason,
                        "language": language, "english_question": english, "flags": flags + again.flags}
        return {"language": language, "english_question": english, "flags": flags}

    # 3 ------------------------------------------------------------------------------
    @timed("normalise")
    async def normalise(state, config):
        cfg = cfg_of(state)
        english = state["english_question"]
        refs, mapped_refs, notes, normalised, flags = [], [], [], english, []
        if cfg.use_citation_normaliser:
            result = normalise_citations(english)
            normalised, refs = result.text, [asdict(r) for r in result.refs]
            if cfg.use_ipc_mapper:
                mapped = map_old_refs(deps.mapper, result.refs, deps.crosswalk if cfg.use_crosswalk else None)
                mapped_refs, notes = [asdict(r) for r in mapped.new_refs], mapped.notes
                if wants_reverse(english) and cfg.use_crosswalk:
                    reverse = map_new_refs(deps.crosswalk, result.refs)       # BNS 318 -> IPC 420
                    notes = notes + reverse.notes
                    mapped.unverified = mapped.unverified or reverse.unverified
                if mapped.unverified:
                    flags.append("mapping_unverified")
        return {"normalised_question": normalised, "refs": refs, "mapped_refs": mapped_refs,
                "mapped_notes": notes, "flags": flags}

    # 4 ------------------------------------------------------------------------------
    @timed("router")
    async def router(state, config):
        if not cfg_of(state).use_router:
            return {"route": "situational", "route_reason": "router_off"}
        decision = await route_query(deps.llm_fast, state["english_question"],
                                     [Ref(**r) for r in state["refs"]], use_llm=True)
        update = {"route": decision.route, "route_reason": decision.reason}
        if decision.route == "refused":
            update["refusal_reason"] = decision.reason
        return update

    # 5a -----------------------------------------------------------------------------
    @timed("lookup")
    async def lookup(state, config):
        ids = sections_for(state["refs"])
        if ids:
            return {"context_ids": ids[:cfg_of(state).final_k]}
        return {"route": "situational", "route_reason": "lookup_miss", "flags": ["lookup_miss"]}

    # 5b -----------------------------------------------------------------------------
    @timed("mapping")
    async def mapping(state, config):
        ids = sections_for(state["mapped_refs"] + state["refs"])
        if ids:
            return {"context_ids": ids[:cfg_of(state).final_k]}
        return {"route": "situational", "route_reason": "mapping_miss", "flags": ["mapping_miss"]}

    # 6 ------------------------------------------------------------------------------
    @timed("enhance")
    async def enhance(state, config):
        cfg, q = cfg_of(state), state["normalised_question"]
        jobs = {}
        if cfg.use_rewrite:
            jobs["rewrite"] = rewrite_query(deps.llm_fast, q)
        if cfg.use_hyde:
            jobs["hyde"] = hyde(deps.llm_fast, q)
        if cfg.use_multi_query:
            jobs["multi"] = multi_query(deps.llm_fast, q)
        done = dict(zip(jobs, await asyncio.gather(*jobs.values())))      # run the LLM helpers in parallel

        queries = [q]
        if done.get("rewrite") and done["rewrite"] not in queries:
            queries.append(done["rewrite"])
        queries += [x for x in done.get("multi", []) if x not in queries]
        for r in state["mapped_refs"]:                                    # IPC 420 -> also search BNS 318
            queries.append(f"Section {r['section']} {ACT_NAMES[r['act']]}")
        return {"queries": queries, "hyde_text": done.get("hyde"),
                "debug": {"queries": queries, "hyde_text": done.get("hyde")}}

    # 7 ------------------------------------------------------------------------------
    @timed("retrieve")
    async def retrieve(state, config):
        cfg = cfg_of(state)
        result = await asyncio.to_thread(
            deps.retriever.retrieve, state["queries"], state.get("hyde_text"),
            SearchFilters.from_dict(state.get("filters")), cfg)
        return {
            "candidates": [asdict(c) for c in result.candidates],
            "pinned_ids": sections_for(state["refs"] + state["mapped_refs"]),
            "flags": result.warnings,
            "debug": {"bm25": [h.section_id for h in result.bm25[:10]],
                      "dense": [h.section_id for h in result.dense[:10]],
                      "fused": [c.section_id for c in result.candidates[:10]]},
        }

    # 8 ------------------------------------------------------------------------------
    @timed("rerank")
    async def rerank(state, config):
        cfg = cfg_of(state)
        candidates = [Candidate(**d) for d in state["candidates"]]
        final = await asyncio.to_thread(deps.retriever.rerank, state["normalised_question"], candidates, cfg)
        top = final[0].rerank_score if final else None
        ids = list(dict.fromkeys(state.get("pinned_ids", []) + [c.section_id for c in final]))
        return {"context_ids": ids, "top_score": top,
                "debug": {"reranked": [(c.section_id, None if c.rerank_score is None else round(c.rerank_score, 3))
                                       for c in final]}}

    # 9 (only when results are weak) --------------------------------------------------
    @timed("corrective")
    async def corrective(state, config):
        new_query = await corrective_rewrite(deps.llm_fast, state["normalised_question"], state["queries"][-1])
        return {"queries": [new_query, state["normalised_question"]], "retries": state.get("retries", 0) + 1,
                "flags": ["corrective_retry"], "debug": {"corrective_query": new_query}}

    # 10 -----------------------------------------------------------------------------
    @timed("generate")
    async def generate(state, config):
        if not cfg_of(state).generate_answer:
            return {"answer": "", "flags": ["generation_skipped"]}
        sections = [ds.get(i) for i in state.get("context_ids", []) if ds.get(i)]
        if not sections:
            return {"answer": "", "flags": ["no_context"]}
        limit = cfg_of(state).context_chars
        context = "\n\n".join(context_block(s, limit) for s in sections)       # keeps punishment sub-sections
        prompt = prompts.ANSWER.invoke({
            "language_name": prompts.LANGUAGE_NAMES.get(state["language"], "simple English"),
            "context": context, "notes": "\n".join(state.get("mapped_notes", [])) or "none",
            "question": state["question"],
        })
        try:
            reply = await deps.llm_answer.ainvoke(prompt, config)     # config lets LangGraph stream the tokens
        except Exception:
            return {"answer": "", "flags": ["llm_error"]}
        return {"answer": str(reply.content).strip()}

    # 11 -----------------------------------------------------------------------------
    @timed("guard_output")
    async def guard_output(state, config):
        lang = state.get("language", "en")
        if "llm_error" in state.get("flags", []):
            return {"answer": f"{UNAVAILABLE}\n\n{DISCLAIMER.get(lang, DISCLAIMER['en'])}",
                    "cited_ids": [], "citations": []}
        typed = {r["section"] for r in state["refs"] + state["mapped_refs"]}
        clean, stripped = sanitise_output(state.get("answer", ""))
        guarded = apply_output_guard(clean, set(state.get("context_ids", [])), lang, typed)
        if stripped:
            guarded.flags.append("active_content_stripped")
        answer, flags, debug = guarded.answer, list(guarded.flags), {}
        if cfg_of(state).use_claim_validation and guarded.cited_ids:
            passages = {i: ds.get(i).text for i in state.get("context_ids", []) if ds.get(i)}
            subs: dict = {}

            def subsection(sid: str, label: str):
                if sid not in subs:
                    subs[sid] = {x.label: x.text for x in parse_subsections(passages[sid])[1]} if sid in passages else {}
                return subs[sid].get(label)

            report = validate_answer(answer, passages, subsection=subsection,
                                     notes="\n".join(state.get("mapped_notes", [])),
                                     change_facts=_change_facts(state), language=lang)
            answer, flags = report.answer, flags + report.flags
            debug = {"claims": report.as_dict()}
            if report.abstained:
                guarded.cited_ids = []
        return {"answer": answer, "cited_ids": guarded.cited_ids, "flags": flags, "debug": debug,
                "citations": [citation_dict(ds.get(i)) for i in guarded.cited_ids]}

    def _change_facts(state) -> dict | None:
        """Reviewed-or-reported change flags for the old sections the user typed. None entries mean 'not reviewed'."""
        merged: dict = {}
        for r in state.get("refs", []):
            if r["act"] not in ("IPC", "CRPC", "IEA"):
                continue
            for d in deps.mapper.to_new_detailed(r["act"], r["section"]):
                for key, val in (("mens_rea", d.mens_rea_changed), ("ingredients", d.ingredients_changed),
                                 ("punishment", d.punishment_changed)):
                    if val is not None:
                        merged[key] = val
                merged["verified"] = merged.get("verified", True) and d.verified
        return merged or None

    # refuse -------------------------------------------------------------------------
    @timed("refuse")
    async def refuse(state, config):
        language = state.get("language") or detect_language(state.get("question", ""))
        lang = language if language in DISCLAIMER else "en"
        reason = state.get("refusal_reason") or "out_of_scope"
        text = REFUSALS.get(reason, REFUSALS["out_of_scope"])[lang]
        if reason == "needs_lawyer":
            text += deps.settings.legal_aid_text
        return {"answer": f"{text}\n\n{DISCLAIMER[lang]}", "citations": [], "cited_ids": [], "route": "refused",
                "language": language, "flags": [f"refused_{reason}"]}

    return {f.__wrapped__.__name__: f for f in (
        guard_input, understand_language, normalise, router, lookup, mapping, enhance, retrieve,
        rerank, corrective, generate, guard_output, refuse)}
