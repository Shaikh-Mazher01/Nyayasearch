
import pytest
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate

from cache import CachedLLM, CacheManager, KVCache, SemanticCache
from tests.conftest import FailingLLM, FakeDense, FakeReranker, HashEmbedder, PromptAwareLLM, build_pipeline

SITUATIONAL = "someone cheated me online by pretending to be my bank"


class CountingLLM:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, prompt, config=None):
        self.calls += 1
        return AIMessage(content=f"reply {self.calls}")


def prompt(text):
    return ChatPromptTemplate.from_messages([("human", "{q}")]).invoke({"q": text})


# ---------------- KV cache ----------------
def test_kv_roundtrip_and_key_depends_on_every_part():
    kv = KVCache()
    key = KVCache.key("llm", "model-a", "hello")
    assert kv.get(key) is None
    kv.set(key, {"x": 1})
    assert kv.get(key) == {"x": 1}
    assert KVCache.key("llm", "model-b", "hello") != key               # another model = another entry
    assert KVCache.key("llm", "model-a", "hello!") != key              # another prompt = another entry
    assert kv.stats()["hits"] == 1 and kv.stats()["entries"] == 1


def test_kv_disabled_and_ttl(monkeypatch):
    kv = KVCache(ttl_s=10)
    kv.set("k", 1)
    kv.enabled = False
    assert kv.get("k") is None                                          # off = no reads
    kv.enabled = True
    import cache.kv as kvmod
    monkeypatch.setattr(kvmod.time, "time", lambda: 10 ** 10)           # far in the future: expired
    assert kv.get("k") is None


# ---------------- cached LLM ----------------
async def test_cached_llm_reuses_replies_and_never_caches_errors():
    inner, kv = CountingLLM(), KVCache()
    llm = CachedLLM(inner, kv, "m")
    first = await llm.ainvoke(prompt("question"))
    second = await llm.ainvoke(prompt("question"))
    assert first.content == second.content == "reply 1" and inner.calls == 1
    await llm.ainvoke(prompt("another question"))
    assert inner.calls == 2

    failing = CachedLLM(FailingLLM(), KVCache(), "m")
    with pytest.raises(RuntimeError):
        await failing.ainvoke(prompt("q"))
    assert len(failing.kv) == 0                                          # the error was not stored


async def test_cached_llm_respects_off_switch():
    inner, kv = CountingLLM(), KVCache()
    llm = CachedLLM(inner, kv, "m")
    kv.enabled = False
    await llm.ainvoke(prompt("q"))
    await llm.ainvoke(prompt("q"))
    assert inner.calls == 2


# ---------------- semantic cache ----------------
def test_semantic_cache_lexical_and_scope():
    sem = SemanticCache(threshold=0.7)
    sem.add("someone cheated me online by pretending to be my bank", "scope-A", {"answer": "A"})
    hit = sem.lookup("someone cheated me online pretending to be my bank", "scope-A")
    assert hit and hit[0] == {"answer": "A"} and hit[1] >= 0.7
    assert sem.lookup("someone cheated me online pretending to be my bank", "scope-B") is None    # other config/corpus
    assert sem.lookup("what is the weather in pune", "scope-A") is None


def test_semantic_cache_embedding_backend():
    sem = SemanticCache(threshold=0.9, embedder=HashEmbedder())
    sem.add("my landlord is not returning my security deposit", "s", {"answer": "deposit"})
    assert sem.backend == "embedding"
    assert sem.lookup("my landlord is not returning my security deposit", "s")[0] == {"answer": "deposit"}
    assert sem.lookup("how do I file an rti application", "s") is None


def test_semantic_cache_persists_between_runs(tmp_path):
    path = tmp_path / "sem.sqlite"
    SemanticCache(path, threshold=0.7).add("cheated online bank money lost", "s", {"answer": "x"})
    again = SemanticCache(path, threshold=0.7)
    assert len(again) == 1 and again.lookup("cheated online bank money lost", "s")[0] == {"answer": "x"}


# ---------------- manager gates ----------------
def test_semantic_never_used_for_questions_that_name_a_section():
    assert CacheManager.semantic_allowed("my tenant deposit is not refunded") is True
    assert CacheManager.semantic_allowed("What is Section 318 of BNS?") is False     # 318 vs 319 look alike to an embedder
    assert CacheManager.semantic_allowed("explain IPC 420", route="situational") is False
    assert CacheManager.semantic_allowed("my deposit", route="lookup") is False


def test_manager_modes():
    manager = CacheManager(KVCache(), None, "off")
    assert manager.kv.enabled is False and manager.response_enabled is False
    manager.set_mode("llm")
    assert manager.kv.enabled is True and manager.response_enabled is False
    manager.set_mode("full")
    assert manager.response_enabled is True
    with pytest.raises(ValueError):
        manager.set_mode("everything")


# ---------------- inside the pipeline ----------------
def cached_pipeline(mode="full", fast=None, **kw):
    manager = CacheManager(KVCache(), SemanticCache(threshold=0.7), mode)
    pipe = build_pipeline(dense=FakeDense(), reranker=FakeReranker(), fast=fast, cache=manager, **kw)
    return pipe, manager


async def test_exact_response_cache_hit():
    fast = PromptAwareLLM()
    pipe, _ = cached_pipeline(fast=fast)
    first = await pipe.ask(SITUATIONAL, debug=True)
    helper_calls = len(fast.prompts)
    second = await pipe.ask(SITUATIONAL, debug=True)
    assert "cache_hit" not in first.flags and "cache_hit" in second.flags
    assert second.answer == first.answer and second.citations == first.citations
    assert second.debug["context_ids"] == first.debug["context_ids"]      # the eval still sees the retrieved ids
    assert len(fast.prompts) == helper_calls                              # no helper LLM call on a hit
    assert second.latency_ms < first.latency_ms * 5 + 50


async def test_semantic_hit_for_a_paraphrase_but_not_across_configs():
    pipe, _ = cached_pipeline()
    await pipe.ask(SITUATIONAL)
    near = await pipe.ask("someone cheated me online pretending to be my bank")
    assert "cache_hit_semantic" in near.flags
    other_config = await pipe.ask("someone cheated me online pretending to be my bank",
                                  config_overrides={"use_hyde": False})
    assert not any(f.startswith("cache_hit") for f in other_config.flags)  # variants must never share answers


async def test_section_questions_use_exact_cache_only():
    pipe, _ = cached_pipeline(answer_text="Cheating is defined in [BNS-318].")
    await pipe.ask("What is Section 318 of BNS?")
    same = await pipe.ask("what is section 318 of bns?   ")                # same after normalising case/spaces
    assert "cache_hit" in same.flags
    near = await pipe.ask("What is Section 319 of BNS?")
    assert not any(f.startswith("cache_hit") for f in near.flags)


async def test_failed_or_ungrounded_answers_are_not_cached():
    pipe, _ = cached_pipeline(answer_llm=FailingLLM())
    first = await pipe.ask(SITUATIONAL)
    assert "llm_error" in first.flags
    second = await pipe.ask(SITUATIONAL)
    assert "cache_hit" not in second.flags

    no_cite, _ = cached_pipeline(answer_text="No idea about this")
    await no_cite.ask("What is Section 318 of BNS?")
    again = await no_cite.ask("What is Section 318 of BNS?")
    assert "cache_hit" not in again.flags and "no_citation" in again.flags


async def test_off_mode_caches_nothing_and_llm_mode_skips_response_cache():
    off, _ = cached_pipeline(mode="off")
    await off.ask(SITUATIONAL)
    assert "cache_hit" not in (await off.ask(SITUATIONAL)).flags
    llm_only, _ = cached_pipeline(mode="llm")
    await llm_only.ask(SITUATIONAL)
    assert "cache_hit" not in (await llm_only.ask(SITUATIONAL)).flags


async def test_cache_hits_appear_in_metrics_and_stream():
    pipe, manager = cached_pipeline()
    await pipe.ask(SITUATIONAL)
    await pipe.ask(SITUATIONAL)
    snap = pipe.metrics.snapshot()
    assert snap["cache_hits"] == 1 and snap["cache_hit_rate"] == 0.5 and "latency_ms_p75" in snap
    events = [e async for e in pipe.ask_stream(SITUATIONAL)]
    assert [e["type"] for e in events] == ["meta", "final"] and "cache_hit" in events[-1]["flags"]
    assert manager.stats()["mode"] == "full"
