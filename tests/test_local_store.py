import numpy as np

from retrieval.docstore import DocStore
from retrieval.filters import SearchFilters
from retrieval.local_store import LocalVectorStore
from tests.conftest import HashEmbedder, make_sections


def make_store(tmp_path, embedder=None, sections=None):
    return LocalVectorStore(embedder or HashEmbedder(), DocStore(sections or make_sections()), tmp_path / "emb.npz")


def test_finds_the_right_section(tmp_path):
    store = make_store(tmp_path)
    hits = store.search("security deposit refunded to the tenant", 3, SearchFilters())
    assert hits[0].section_id == "MTA-11" and hits[0].source == "dense"
    assert len({h.section_id for h in hits}) == len(hits)                 # one hit per section


def test_filters_and_omitted_sections(tmp_path):
    store = make_store(tmp_path)
    only_ita = store.search("cheating personation computer", 5, SearchFilters(acts=["ITA"]))
    assert only_ita and all(h.section_id.startswith("ITA") for h in only_ita)
    assert all(h.section_id != "BNS-99" for h in store.search("old repealed example omitted", 10, SearchFilters()))


def test_index_file_is_reused_and_rebuilt_on_change(tmp_path):
    first = HashEmbedder()
    make_store(tmp_path, first).search("cheating", 3, SearchFilters())
    assert first.document_calls == 1 and (tmp_path / "emb.npz").exists()

    second = HashEmbedder()
    make_store(tmp_path, second).search("cheating", 3, SearchFilters())
    assert second.document_calls == 0                                      # loaded from disk, no re-embedding

    changed = make_sections()
    changed[0].text += " extra words that change the fingerprint"
    third = HashEmbedder()
    make_store(tmp_path, third, changed).search("cheating", 3, SearchFilters())
    assert third.document_calls == 1                                       # corpus changed -> rebuilt


def test_vector_count_and_matrix_shape(tmp_path):
    store = make_store(tmp_path)
    assert store.vector_count() >= len(make_sections())
    assert np.load(tmp_path / "emb.npz")["matrix"].shape[0] == store.vector_count()
