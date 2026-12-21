"""Subsection-level old -> new mapping (v1.3). No network, no LLM."""
import json
from pathlib import Path

import pytest

from enhancement.citation_normaliser import Ref
from enhancement.ipc_bns_mapper import map_old_refs
from enhancement.section_mapper import SectionMapper, split_ref
from ingestion.models import Section
from retrieval.docstore import DocStore
from scripts.verify_subsections import check

MAP = "data/mappings/section_map.json"


@pytest.fixture(scope="module")
def mapper():
    return SectionMapper.load(MAP)


@pytest.mark.parametrize("text,expected", [
    ("318(4)", ("318", "(4)")), ("65b(4)(a)", ("65B", "(4)(a)")), ("420", ("420", "")),
    (" 316 ( 2 ) ", ("316", "(2)")), ("376DA", ("376DA", "")),
])
def test_split_ref(text, expected):
    assert split_ref(text) == expected


@pytest.mark.parametrize("old,new_ref", [
    ("405", "316(1)"), ("406", "316(2)"), ("407", "316(3)"), ("408", "316(4)"), ("409", "316(5)"),
    ("415", "318(1)"), ("417", "318(2)"), ("418", "318(3)"), ("420", "318(4)"),
    ("416", "319(1)"), ("419", "319(2)"),
    ("463", "336(1)"), ("464", "335"), ("465", "336(2)"), ("468", "336(3)"), ("469", "336(4)"),
    ("470", "340(1)"), ("471", "340(2)"),
])
def test_ipc_subsection_equivalents(mapper, old, new_ref):
    subs = mapper.to_new_detailed("IPC", old)
    assert [s.new_ref for s in subs] == [new_ref]


def test_evidence_act_to_bsa(mapper):
    assert mapper.to_new_detailed("IEA", "65A")[0].new_ref == "62"
    assert mapper.to_new_detailed("IEA", "65B")[0].new_ref == "63"
    assert mapper.to_new_detailed("IEA", "65B(4)")[0].new_ref == "63(4)"


def test_to_new_carries_subsections_and_section(mapper):
    m = mapper.to_new("ipc", "420")
    assert m.new_sections == ["318"]                    # section level unchanged (old behaviour)
    assert [s.new_ref for s in m.subsections] == ["318(4)"]


def test_sections_missing_from_section_map_now_resolve(mapper):
    for old, section in [("407", "316"), ("408", "316"), ("417", "318"), ("418", "318"), ("464", "335")]:
        m = mapper.to_new("IPC", old)
        assert m is not None and m.new_sections == [section]
        assert m.verified is False                     # added from secondary sources, flagged
    assert mapper.to_new("IEA", "65A").new_sections == ["62"]


def test_unmapped_provision_returns_none(mapper):
    assert mapper.to_new("IPC", "99999") is None
    assert mapper.to_new_detailed("IPC", "99999") == []


def test_subsection_input_falls_back_to_section_entries(mapper):
    assert mapper.to_new("IEA", "65B(4)").subsections[0].new_ref == "63(4)"
    assert mapper.to_new("IPC", "405(1)").subsections[0].new_ref == "316(1)"


def test_change_flags_are_not_collapsed(mapper):
    p417 = mapper.to_new_detailed("IPC", "417")[0]
    assert p417.punishment_changed is True and p417.mens_rea_changed is False
    assert mapper.to_new_detailed("IPC", "420")[0].punishment_changed is False
    # 'not reviewed' must stay None and be worded that way, never 'unchanged'
    unreviewed = mapper.to_new_detailed("IPC", "463")[0]
    assert unreviewed.mens_rea_changed is None
    assert "mens rea not reviewed" in unreviewed.describe()
    assert "mens rea unchanged" not in unreviewed.describe()


def test_every_entry_is_unverified_until_a_person_checks_it():
    data = json.loads(Path("data/mappings/subsection_map.json").read_text(encoding="utf-8"))
    for act, block in data.items():
        if act.startswith("_"):
            continue
        for entries in block["map"].values():
            assert all(e["verified"] is False for e in entries)


def test_reverse_lookup(mapper):
    assert [d.old_ref for d in mapper.to_old_detailed("BNS", "318(4)")] == ["420"]
    assert {d.old_ref for d in mapper.to_old_detailed("BNS", "318")} == {"415", "417", "418", "420"}
    assert "IPC 417" in mapper.to_old("BNS", "318") and "IPC 420" in mapper.to_old("BNS", "318")
    assert {"IPC 405", "IPC 409"} <= set(mapper.to_old("BNS", "316"))


def test_notes_for_llm_name_the_subsection_and_the_change(mapper):
    result = map_old_refs(mapper, [Ref("IPC", "417", "417 IPC")])
    text = " ".join(result.notes)
    assert "BNS 318(2)" in text and "up to 1 year" in text and "up to 3 years" in text
    assert "punishment changed" in text and "legal ingredients unchanged" in text
    assert result.unverified is True
    assert [(r.act, r.section) for r in result.new_refs] == [("BNS", "318")]   # retrieval still uses the section


def test_section_only_entry_tells_the_llm_not_to_guess_the_subsection(mapper):
    # IPC 34 -> BNS 3 exists in section_map only
    result = map_old_refs(mapper, [Ref("IPC", "34", "34 IPC")])
    assert "do not guess" in " ".join(result.notes)


def test_no_entry_is_reported_not_invented(mapper):
    result = map_old_refs(mapper, [Ref("IPC", "99999", "99999 IPC")])
    assert "no entry" in result.notes[0] and result.new_refs == []


def test_verify_script_detects_missing_section_and_marker(mapper):
    sub = mapper.sub
    bns318 = Section(**_section("BNS", "318", "318. Cheating.— (1) Whoever deceives. (2) Whoever cheats shall be punished."))
    rows = check({"IPC": {"new_act": "BNS", "map": {"417": sub["IPC"]["map"]["417"], "420": sub["IPC"]["map"]["420"],
                                                    "464": sub["IPC"]["map"]["464"]}}}, DocStore([bns318]))
    by_old = {r["old"]: r for r in rows}
    assert by_old["IPC 417"]["status"] == "ok"           # (2) marker present
    assert by_old["IPC 420"]["status"] == "NO_MARKER"    # text above has no (4)
    assert by_old["IPC 464"]["status"] == "MISSING"      # BNS-335 not indexed


def _section(short, no, text):
    # build kwargs from whatever the Section model requires
    fields = Section.model_fields
    base = {"id": f"{short}-{no}", "short": short, "section_no": no, "title": "t", "text": text,
            "act": "Act", "act_name": "Act", "year": 2023}
    return {k: v for k, v in base.items() if k in fields}
