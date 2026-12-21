import json
from pathlib import Path
from types import SimpleNamespace

from ingestion.models import Section
from retrieval.context import context_block, fit_text

LONG = ("318. Cheating.—(1) Whoever deceives any person. " + "Illustration (a) A tells a story. " * 120 +
        "(2) Whoever cheats shall be punished with imprisonment up to three years, or with fine. "
        "(3) Whoever cheats a protected person shall be punished with imprisonment up to five years. "
        "(4) Whoever cheats and induces delivery of property shall be punished with imprisonment up to seven years.")


def test_short_text_is_untouched():
    assert fit_text("short text", 3000) == "short text"


def test_punishment_subsections_survive_truncation():
    out = fit_text(LONG, 1500)
    assert len(out) <= 1700
    assert "up to three years" in out and "up to five years" in out and "up to seven years" in out
    assert out.startswith("318. Cheating")
    assert "[…]" in out                                   # the model can see that text was left out


def test_text_without_subsections_falls_back_to_a_plain_cut():
    out = fit_text("word " * 2000, 500)
    assert len(out) <= 500


def test_context_block_header():
    s = SimpleNamespace(id="BNS-318", title="Cheating", as_on="2024", text="x" * 10, label=lambda: "BNS section 318")
    assert context_block(s, 100).startswith("[BNS-318] BNS section 318 - Cheating (as on 2024)\n")


def test_real_bns_318_keeps_its_penalties():
    """Regression test for the bug where text[:2500] cut the penalty (first 'imprisonment' sits at char ~2,800)."""
    path = Path(__file__).resolve().parent.parent / "data" / "processed" / "sections.jsonl"
    rows = {r["id"]: r for r in map(json.loads, filter(str.strip, path.read_text(encoding="utf-8").splitlines()))}
    section = Section(**rows["BNS-318"])
    assert "imprisonment" not in section.text[:2500]            # why the old cut-off lost the penalty
    out = fit_text(section.text, 3000)
    assert len(out) <= 3100
    for years in ("three years", "five years", "seven years"):
        assert years in out
