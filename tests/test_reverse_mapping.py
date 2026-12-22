"""New-law -> old-law questions ("BNS 318 replaced which IPC section?") used to fall through to "could not find"."""
import pytest

from enhancement.citation_normaliser import normalise_citations
from enhancement.ipc_bns_mapper import map_new_refs, wants_reverse
from enhancement.router import rule_route
from graph.nodes import GraphDeps
from graph.pipeline import NyayaPipeline
from tests.conftest import FakeDense, FakeReranker, build_pipeline, make_answer_llm


@pytest.mark.parametrize("q", ["BNS 318 replaced which IPC section?", "What was BNS 103 previously called?",
                               "BNS 318 ka purana section kya hai", "which IPC section is the counterpart of BNS 318"])
def test_reverse_questions_are_detected(q):
    assert wants_reverse(q)


@pytest.mark.parametrize("q", ["What is Section 318 of BNS?", "punishment for cheating under BNS 318"])
def test_plain_lookups_are_not_reverse(q):
    assert not wants_reverse(q)


def test_router_sends_reverse_questions_to_the_mapping_path():
    refs = normalise_citations("BNS 318 replaced which IPC section?").refs
    assert rule_route("BNS 318 replaced which IPC section?", refs).route == "mapping"


def test_map_new_refs_names_the_old_section(crosswalk):
    refs = normalise_citations("BNS 318 replaced which IPC section?").refs
    notes = " ".join(map_new_refs(crosswalk, refs).notes)
    assert "IPC 420" in notes and "318" in notes


def test_unknown_new_section_says_no_counterpart(crosswalk):
    refs = normalise_citations("BNS 999 replaced which IPC section?").refs
    assert "no old-law counterpart" in " ".join(map_new_refs(crosswalk, refs).notes)


async def test_reverse_question_end_to_end(crosswalk):
    base = build_pipeline(dense=FakeDense(), reranker=FakeReranker())
    d = base.deps
    answer = "BNS 318 replaced IPC 420 [BNS-318]."
    deps = GraphDeps(d.settings, d.llm_fast, make_answer_llm(answer), d.docstore, d.retriever, d.mapper, crosswalk)
    pipe = NyayaPipeline(deps, base.base_config, base.metrics, True)
    result = await pipe.ask("BNS 318 replaced which IPC section?", debug=True)
    assert result.route == "mapping"
    assert "IPC 420" in result.answer and result.citations[0]["id"] == "BNS-318"
    assert "no_citation" not in result.flags and "abstained_unsupported" not in result.flags
