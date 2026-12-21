from ingestion.acts_registry import ActSpec
from ingestion.pdf_reader import clean_text
from ingestion.section_parser import find_missing, parse_indiacode, parse_model_law

SPEC = ActSpec("TST", "Test Act", 2023, "tst.pdf", "indiacode", 6)

INDIACODE = """
ARRANGEMENT OF SECTIONS
1. Short title.
2. Definitions.
BE it enacted by Parliament as follows:––
CHAPTER I
1. Short title, commencement and application.––(1) This Act may be called the Test Act.
2. Definitions. – In this Act, unless the context otherwise requires,
(1) "act" means an act.
3. Cheating.—(1) Whoever deceives
any person commits cheating.
1. Subs. by Act 24 of 2019, s. 2, for "old words".
4. Punishment of abetment if act abetted is committed in consequence and where no express
provision is made.—Whoever abets shall be punished.
5. [Repealed example heading.]—Omitted by Act 5 of 2020.
6. Last section.—Text of the last section.
THE FIRST SCHEDULE
CLASSIFICATION OF OFFENCES 1. something 2. something else
"""


def test_clean_text_removes_watermark_and_page_numbers():
    raw = "e\nd\nHello world\n12\nC\nSecond line\nPage 3 of 9"
    assert clean_text(raw) == "Hello world\nSecond line"


def test_indiacode_parses_all_styles():
    sections = parse_indiacode("[As on the 1st May, 2025]", INDIACODE, SPEC)
    by_no = {s.section_no: s for s in sections}
    assert sorted(by_no, key=int) == ["1", "2", "3", "4", "5", "6"]
    assert by_no["1"].as_on == "1st May, 2025"
    assert by_no["3"].title == "Cheating"
    assert "commits cheating" in by_no["3"].text
    assert by_no["4"].title.startswith("Punishment of abetment")         # heading wrapped onto 2 lines
    assert by_no["5"].status == "omitted"
    assert find_missing(sections, SPEC) == []


def test_footnote_is_not_a_section_and_schedule_is_cut():
    sections = parse_indiacode("", INDIACODE, SPEC)
    assert len(sections) == 6                                             # the "1. Subs. by Act..." footnote did not count
    assert "CLASSIFICATION" not in {s.section_no: s for s in sections}["6"].text


def test_find_missing_reports_gaps():
    sections = parse_indiacode("", INDIACODE.replace("3. Cheating", "Cheating"), SPEC)
    assert 3 in find_missing(sections, SPEC)


MODEL = """
ARRANGEMENT OF CLAUSES
CHAPTER I
1. Short title.
2. Definitions.
CHAPTER II
3. Security deposit.
THE MODEL ACT
BE it enacted by the State as follows:
1. (1) This Act may be called the Tenancy Act. Short title.
2. In this Act, unless the context requires, Definitions.
7 of 3. (1) The security deposit shall be refunded. Security deposit.
THE FIRST SCHEDULE
1. Name and address of the landlord
"""


def test_model_law_uses_arrangement_titles_and_margin_prefix():
    spec = ActSpec("MTA", "Model Tenancy Act", 2021, "m.pdf", "model_law", 3)
    sections = parse_model_law("", MODEL, spec)
    assert [s.section_no for s in sections] == ["1", "2", "3"]
    assert sections[2].title == "Security deposit"
    assert "refunded" in sections[2].text and "landlord" not in sections[2].text   # schedule excluded
