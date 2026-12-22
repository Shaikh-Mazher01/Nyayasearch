"""Shared test fixtures. Nothing here touches the network: LLMs, Pinecone and the re-ranker are faked."""
import itertools
import os

os.environ["LANGSMITH_TRACING"] = "false"       # no traces during tests
os.environ["LANGCHAIN_TRACING_V2"] = "false"

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.config import PipelineConfig, Settings
from app.deps import Services
from enhancement.section_mapper import SectionMapper
from graph.nodes import GraphDeps
from graph.pipeline import NyayaPipeline
from ingestion.models import Section
from observability.feedback import FeedbackService
from observability.metrics import Metrics
from retrieval.bm25 import BM25Index
from retrieval.docstore import DocStore
from retrieval.hybrid import HybridRetriever
from retrieval.types import Hit

ROOT_MAP = "data/mappings/section_map.json"


def _sec(short, act, no, title, text, year=2023, status="in_force"):
    return Section(id=f"{short}-{no}", short=short, act_name=act, section_no=no, title=title,
                   text=f"{no}. {title}.— {text}", year=year, as_on="test date", status=status)


def make_sections() -> list[Section]:
    """Small made-up corpus (test data only, NOT official law text)."""
    return [
        _sec("BNS", "Bharatiya Nyaya Sanhita", "318", "Cheating", "Whoever deceives a person fraudulently and induces delivery of property commits cheating."),
        _sec("BNS", "Bharatiya Nyaya Sanhita", "303", "Theft", "Whoever dishonestly takes movable property out of the possession of a person commits theft."),
        _sec("BNS", "Bharatiya Nyaya Sanhita", "103", "Punishment for murder", "Whoever commits murder shall be punished with death or imprisonment for life."),
        _sec("BNS", "Bharatiya Nyaya Sanhita", "316", "Criminal breach of trust", "Whoever is entrusted with property and dishonestly misappropriates it."),
        _sec("ITA", "Information Technology Act", "66C", "Punishment for identity theft", "Whoever fraudulently uses the electronic signature, password or unique identification feature of another person.", 2000),
        _sec("ITA", "Information Technology Act", "66D", "Punishment for cheating by personation by using computer resource", "Whoever cheats by personation by means of any communication device or computer resource.", 2000),
        _sec("MTA", "Model Tenancy Act", "11", "Security deposit", "The security deposit shall be refunded to the tenant on the date of taking over vacant possession from the tenant.", 2021),
        _sec("RTI", "Right to Information Act", "6", "Request for obtaining information", "A person who desires to obtain any information shall make a request in writing to the Public Information Officer.", 2005),
        _sec("BNS", "Bharatiya Nyaya Sanhita", "99", "Old repealed example", "Omitted", status="omitted"),
    ]


class PromptAwareLLM:
    """Fake 'fast' model: answers helper prompts (rewrite, HyDE, translate, route ...) by looking at the prompt."""
    def __init__(self):
        self.prompts: list[str] = []

    async def ainvoke(self, prompt, config=None):
        text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
        self.prompts.append(text)
        if "Classify the user's message" in text:
            return AIMessage(content='{"route": "out_of_scope"}' if "weather" in text else '{"route": "situational"}')
        if "Translate the user's message" in text:
            return AIMessage(content="my landlord is not returning my deposit")
        if "hypothetical paragraph" in text:
            return AIMessage(content="A person who cheats by personation using a computer resource shall be punished.")
        if "different search queries" in text:
            return AIMessage(content='["cheating online fraud", "personation computer resource", "fraud by deception"]')
        return AIMessage(content="punishment for cheating by personation using computer resource")


class FakeDense:
    def __init__(self, ids=("ITA-66D", "BNS-318"), fail=False):
        self.ids, self.fail = ids, fail

    def search(self, text, k, filters, is_hypothetical=False):
        if self.fail:
            raise RuntimeError("pinecone down")
        return [Hit(i, 1.0 - n * 0.1, "dense") for n, i in enumerate(self.ids)]


class FakeReranker:
    def __init__(self, score=5.0):
        self.score_value = score

    def score(self, pairs):
        return [self.score_value - i * 0.1 for i in range(len(pairs))]


ANSWER = "Cheating by personation online is covered by [ITA-66D]. Cheating in general is covered by [BNS-318]."


def make_answer_llm(text=ANSWER):
    return GenericFakeChatModel(messages=itertools.cycle([AIMessage(content=text)]))


class FailingLLM:
    """Fake answer model that always fails, like a rate-limited Groq."""
    async def ainvoke(self, prompt, config=None):
        raise RuntimeError("429 rate limit")


class HashEmbedder:
    """Deterministic bag-of-words 'embedding' (no model download): similar word sets give similar vectors."""
    model_name = "hash-embedder"

    def __init__(self, dim=64):
        self.dim, self.document_calls = dim, 0

    def _vec(self, text):
        import re
        import zlib
        v = [0.0] * self.dim
        for w in re.findall(r"\w+", text.lower()):
            v[zlib.crc32(w.encode()) % self.dim] += 1.0
        norm = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / norm for x in v]

    def embed_documents(self, texts, batch_size=32):
        self.document_calls += 1
        return [self._vec(t) for t in texts]

    def embed_query(self, text, is_hypothetical=False):
        return self._vec(text)


def build_pipeline(dense=None, reranker=None, fast=None, answer_text=ANSWER, config=None, metrics=None,
                   cache=None, answer_llm=None):
    ds = DocStore(make_sections())
    retriever = HybridRetriever(ds, BM25Index(ds.all()), dense, reranker)
    deps = GraphDeps(Settings(_env_file=None, groq_api_key="x"), fast or PromptAwareLLM(),
                     answer_llm or make_answer_llm(answer_text), ds, retriever, SectionMapper.load(ROOT_MAP))
    cfg = config or PipelineConfig(use_dense=dense is not None, use_rerank=reranker is not None)
    return NyayaPipeline(deps, cfg, metrics or Metrics(), allow_overrides=True, cache=cache)


@pytest.fixture
def pipeline():
    return build_pipeline(dense=FakeDense(), reranker=FakeReranker())


@pytest.fixture
def services(tmp_path):
    settings = Settings(_env_file=None, groq_api_key="x", pinecone_api_key="x", admin_api_key="Zq81-vNd47-Lm20-Xc95",
                        rate_limit_per_minute=1000, allow_config_overrides=True)
    pipe = build_pipeline(dense=FakeDense(), reranker=FakeReranker(), metrics=Metrics())
    d = pipe.deps
    return Services(settings, d.docstore, d.mapper, d.retriever, pipe, pipe.metrics,
                    FeedbackService(None, tmp_path / "feedback.jsonl"))


# ---------- v2 legal fixtures (use the SHIPPED data files: statutes + crosswalk) ----------
@pytest.fixture(scope="session")
def statutes():
    from legal.statutes import StatuteStore
    return StatuteStore.load()


@pytest.fixture(scope="session")
def crosswalk():
    from legal.crosswalk import Crosswalk
    return Crosswalk.load(reviews_path=ROOT_REVIEWS_EMPTY)


ROOT_REVIEWS_EMPTY = "/nonexistent/reviews.jsonl"


@pytest.fixture
def legal_client(tmp_path, statutes, crosswalk):
    from fastapi.testclient import TestClient

    from app.main import create_app
    pipe = build_pipeline(metrics=Metrics())
    d = pipe.deps
    settings = Settings(_env_file=None, groq_api_key="x", rate_limit_per_minute=1000)
    svc = Services(settings, d.docstore, d.mapper, d.retriever, pipe, pipe.metrics,
                   FeedbackService(None, tmp_path / "f.jsonl"), None, statutes, crosswalk)
    return TestClient(create_app(svc))
