"""Headless UI tests: every page runs against the real /v1 API (in-process) with no network."""
import pytest


from streamlit.testing.v1 import AppTest

import ui.lib as lib  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

PAGES = [str(ROOT / "ui/pages" / n) for n in ("1_Provisions.py", "2_Mapping.py", "3_Compare.py", "4_Evidence_and_Scenario.py",
                                               "5_Evaluation.py", "6_Review_queue.py")]


@pytest.fixture
def api_in_process(legal_client, monkeypatch):
    class _Api(lib.Api):
        def __init__(self, base="http://testserver", client=None):
            super().__init__(base, legal_client)
    monkeypatch.setattr(lib, "Api", _Api)
    return legal_client


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_exception(page, api_in_process):
    at = AppTest.from_file(page, default_timeout=30).run()
    assert not at.exception, at.exception


def test_provision_page_shows_badge_and_text(api_in_process):
    at = AppTest.from_file(PAGES[0], default_timeout=30).run()
    at.button[0].click().run()
    assert not at.exception
    body = " ".join(m.value for m in at.markdown)
    assert "UNVERIFIED" in body or "MACHINE-CHECKED" in body
    assert "HUMAN VERIFIED" not in body


def test_mapping_page_never_shows_human_verified_by_default(api_in_process):
    at = AppTest.from_file(PAGES[1], default_timeout=30).run()
    at.button[0].click().run()
    assert not at.exception
    assert "HUMAN VERIFIED" not in " ".join(m.value for m in at.markdown)


def test_badges():
    assert "UNVERIFIED" in lib.badge("nonsense")
    assert "NOT legal verification" in lib.badge_help("machine_checked")
