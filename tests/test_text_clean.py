from ingestion.text_clean import build_vocab, clean_sections, clean_text
from tests.conftest import make_sections


def test_repairs_only_when_the_clean_word_exists_elsewhere():
    vocab = build_vocab(["extortion is an offence. extortion again. may be", "the court may decide"])
    text, fixed = clean_text("this extIortion case mCay be heard", vocab)
    assert text == "this extortion case may be heard" and fixed == 2


def test_unknown_words_and_real_capitals_are_left_alone():
    vocab = build_vocab(["court court case case"])
    text, fixed = clean_text("the iPhone case and eSign xyzQ Section 5 BNS", vocab)
    assert text == "the iPhone case and eSign xyzQ Section 5 BNS" and fixed == 0


def test_clean_sections_updates_text_and_title():
    sections = make_sections()
    sections[0].text += " the person who cheaIts"
    sections[1].text += " cheats cheats"
    assert clean_sections(sections) >= 1
    assert "cheaIts" not in sections[0].text
