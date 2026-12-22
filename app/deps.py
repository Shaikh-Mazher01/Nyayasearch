"""Builds every long-lived object once at startup (the "service container"),
so route handlers stay thin and tests can swap in fakes."""
import logging
from dataclasses import dataclass

from app.config import PipelineConfig, Settings
from cache.manager import CacheManager, build_cache
from enhancement.section_mapper import SectionMapper
from graph.nodes import GraphDeps
from graph.pipeline import NyayaPipeline
from legal.crosswalk import Crosswalk
from legal.statutes import StatuteStore
from llm.groq import build_llms
from observability.feedback import FeedbackService
from observability.metrics import Metrics
from retrieval.bm25 import BM25Index
from retrieval.docstore import DocStore
from retrieval.embeddings import Embedder
from retrieval.hybrid import HybridRetriever
from retrieval.local_store import LocalVectorStore
from retrieval.pinecone_store import PineconeStore
from retrieval.reranker import Reranker

log = logging.getLogger("services")


@dataclass
class Services:
    settings: Settings
    docstore: DocStore
    mapper: SectionMapper
    retriever: HybridRetriever
    pipeline: NyayaPipeline
    metrics: Metrics
    feedback: FeedbackService
    cache: CacheManager | None = None
    statutes: StatuteStore | None = None
    crosswalk: Crosswalk | None = None

    def rebuild_bm25(self) -> None:
        """Called after /ingest adds new sections."""
        self.retriever.bm25 = BM25Index(self.docstore.all())


def build_services(settings: Settings) -> Services:
    docstore = DocStore.load(settings.sections_path)
    if len(docstore) == 0:
        log.warning("No sections found at %s - run: python -m ingestion.run_ingest", settings.sections_path)
    mapper = SectionMapper.load(settings.mapping_path)

    embedder = Embedder(settings.embedding_model)          # shared: dense search and the semantic cache
    if settings.vector_backend == "local":
        dense = LocalVectorStore(embedder, docstore, settings.cache_dir / "embeddings.npz")
    elif settings.pinecone_api_key:
        dense = PineconeStore(settings, embedder)
    else:
        dense = None
        log.warning("PINECONE_API_KEY is empty - running with BM25 only")

    statutes = StatuteStore.load(settings.provisions_path)
    crosswalk = Crosswalk.load(settings.crosswalk_path)
    legal_digest = f"{statutes.digest()}:{crosswalk.digest()}"
    cache = build_cache(settings, embedder)
    reranker = Reranker(settings.reranker_model, kv=cache.kv)
    retriever = HybridRetriever(docstore, BM25Index(docstore.all()), dense, reranker)

    llms = build_llms(settings, cache.kv)
    metrics = Metrics()
    pipeline = NyayaPipeline(
        GraphDeps(settings, llms.fast, llms.answer, docstore, retriever, mapper, crosswalk, legal_digest),
        PipelineConfig(), metrics, settings.allow_config_overrides, cache)

    client = None
    if settings.langsmith_tracing:
        from langsmith import Client
        client = Client()
    feedback = FeedbackService(client, settings.processed_dir / "feedback.jsonl")
    return Services(settings, docstore, mapper, retriever, pipeline, metrics, feedback, cache, statutes, crosswalk)
