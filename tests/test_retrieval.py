from app.config import PipelineConfig
from retrieval.bm25 import BM25Index, stem
from retrieval.chunking import split_for_embedding
from retrieval.filters import SearchFilters
from retrieval.fusion import rrf_fusion, weighted_fusion
from retrieval.types import Hit
from tests.conftest import FakeDense, build_pipeline, make_sections


def hits(*ids, source="bm25"):
    return [Hit(i, 10 - n, source) for n, i in enumerate(ids)]


def test_rrf_prefers_documents_found_by_both():
    fused = rrf_fusion([hits("A", "B", "C"), hits("B", "D", "A", source="dense")], k=60)
    assert fused[0].section_id == "B"
    assert fused[0].sources == ["bm25", "dense"]
    assert round(fused[0].score, 5) == round(1 / 62 + 1 / 61, 5)          # rank starts at 1


def test_weighted_fusion_alpha_moves_the_winner():
    bm, de = [hits("A", "B")], [hits("B", "A", source="dense")]
    assert weighted_fusion(bm, de, alpha=0.0)[0].section_id == "A"       # only BM25 counts
    assert weighted_fusion(bm, de, alpha=1.0)[0].section_id == "B"       # only dense counts


def test_bm25_stemming_and_numbers():
    assert stem("cheated") == stem("cheating") == "cheat"
    index = BM25Index(make_sections())
    found = index.search("Section 318", 3, SearchFilters())
    assert found[0].section_id == "BNS-318"
    assert [h.section_id for h in index.search("someone cheated me", 3, SearchFilters())][0] in ("BNS-318", "ITA-66D")


def test_filters_hide_omitted_and_limit_acts():
    index = BM25Index(make_sections())
    assert all(h.section_id != "BNS-99" for h in index.search("old repealed example omitted", 5, SearchFilters()))
    only_ita = index.search("cheating", 5, SearchFilters(acts=["ITA"]))
    assert only_ita and all(h.section_id.startswith("ITA") for h in only_ita)
    assert SearchFilters(acts=["BNS"]).to_pinecone() == {"$and": [{"short": {"$in": ["BNS"]}}, {"status": {"$eq": "in_force"}}]}


def test_long_sections_become_overlapping_parts():
    sec = make_sections()[0].model_copy(update={"text": "word " * 500})
    parts = split_for_embedding(sec, max_words=200, overlap=40)
    assert len(parts) == 3 and parts[0][0] == "BNS-318#0"
    assert parts[1][1].startswith("Bharatiya Nyaya Sanhita (BNS) Section 318")


def test_hybrid_degrades_to_bm25_when_dense_fails():
    pipe = build_pipeline(dense=FakeDense(fail=True), reranker=None)
    result = pipe.deps.retriever.retrieve(["cheating"], None, SearchFilters(), PipelineConfig())
    assert "dense_unavailable" in result.warnings and result.candidates
