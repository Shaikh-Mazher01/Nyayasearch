"""Step 2 of ingestion: clean text -> list of Section (one per section of the Act).

Two layouts exist in our PDFs:
  1. "indiacode"  : 318. Cheating.—(1) Whoever ...        (BNS, BNSS, BSA, CPA, IT Act, RTI)
  2. "model_law"  : headings sit in the margin, so we take titles from the
                    "Arrangement of clauses" list and split the body by number (Model Tenancy Act)
"""
import re

from .acts_registry import ActSpec
from .models import Section

DASH = "\u2014\u2013"   # em dash and en dash - different Acts use different ones

# "318. Cheating.—(1) ..."   (a heading may wrap onto a second line)
HEADING = re.compile(
    r"(?m)^[ \t]*(?:\d{1,2}\[)?(\d{1,3}[A-Z]{0,2})\.[ \t]+"
    r"(\d{0,2}\[?[A-Z][^\n" + DASH + r"]*(?:\n(?!\d{1,3}[A-Z]{0,2}\.)[^\n" + DASH + r"]*)?)"
    r"\.?[ \t]*[" + DASH + r"]+"
)
# "255.—Public servant disobeying ....—Whoever"  (dash right after the number)
HEADING_DASH_FIRST = re.compile(
    r"(?m)^[ \t]*(?:\d{1,2}\[)?(\d{1,3}[A-Z]{0,2})\.[" + DASH + r"]+"
    r"([A-Z][^\n]*?(?:\n(?!\d{1,3}[A-Z]{0,2}\.)[^\n]*?)?)\.[" + DASH + r"]+"
)
# "15. Omitted"  /  "49. [Composition of Tribunal.]—Omitted by ..."
OMITTED_PLAIN = re.compile(r"(?m)^[ \t]*(?:\d{1,2}\[)?(\d{1,3}[A-Z]{0,2})\.[ \t]+(\[?(?:Omitted|Repealed)[^\n]*)$")
OMITTED_BRACKET = re.compile(
    r"(?m)^[ \t]*(?:\d{1,2}\[)?(\d{1,3}[A-Z]{0,2})\.[ \t]+(\[[^\]]*\])[" + DASH + r".\s]*Omitted"
)


SCHEDULE_START = re.compile(
    r"(?m)^[ \t]*(?:THE (?:FIRST |SECOND )?SCHEDULE|SCHEDULE|STATEMENT OF OBJECTS AND REASONS|APPENDIX)\b"
)


def _base(number: str) -> int:
    """'103A' -> 103"""
    return int(re.match(r"\d+", number).group())


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_as_on(raw: str) -> str:
    """Page 1 says '[As on the 6th October, 2025]'."""
    m = re.search(r"\[As on(?: the)? ([^\]]+)\]", raw)
    return _squash(m.group(1)) if m else ""


def _keep_increasing(hits: list[tuple[int, str, str]]) -> list[tuple[int, str, str]]:
    """Section numbers only go up. Dropping anything that goes backwards removes
    false matches such as footnotes ("1. Subs. by Act 24 of 2019 ...")."""
    kept, prev = [], 0
    for pos, number, title in sorted(hits):
        b = _base(number)
        if b in (prev, prev + 1) or prev < b <= prev + 3:
            kept.append((pos, number, title))
            prev = b
    return kept


def parse_indiacode(raw: str, clean: str, spec: ActSpec) -> list[Section]:
    start = re.search(r"(?i)be it enacted", clean)       # skips the table of contents
    body = clean[start.start():] if start else clean

    hits = []
    for rx in (HEADING, HEADING_DASH_FIRST, OMITTED_PLAIN, OMITTED_BRACKET):
        for m in rx.finditer(body):
            title = re.sub(r"\d{0,2}\[|\]", "", _squash(m.group(2))).strip(" .")   # drop "6[" markers
            hits.append((m.start(), m.group(1), title))
    hits = _keep_increasing(hits)

    # The last section must stop where the Schedules / Statement of Objects begin,
    # otherwise it swallows them (BNSS section 531 would become 27,000 words).
    body_end = len(body)
    if hits:
        tail = SCHEDULE_START.search(body, hits[-1][0])
        if tail:
            body_end = tail.start()

    as_on = extract_as_on(raw)
    best: dict[str, Section] = {}
    for i, (pos, number, title) in enumerate(hits):
        end = hits[i + 1][0] if i + 1 < len(hits) else body_end
        text = _squash(body[pos:end])
        omitted = len(text) < 400 and bool(re.search(r"Omitted|Repealed", text))
        sec = Section(
            id=f"{spec.short}-{number}", short=spec.short, act_name=spec.act_name,
            section_no=number, title=title, text=text, year=spec.year, as_on=as_on,
            status="omitted" if omitted else "in_force", source_file=spec.filename,
        )
        if sec.id not in best or len(sec.text) > len(best[sec.id].text):   # same id twice -> keep longest
            best[sec.id] = sec
    return list(best.values())


def parse_model_law(raw: str, clean: str, spec: ActSpec) -> list[Section]:
    enacted = re.search(r"(?i)be it enacted", clean)
    arrangement = clean[clean.find("ARRANGEMENT OF CLAUSES"):enacted.start()]
    titles = {
        int(m.group(1)): _squash(m.group(2)).strip(" .")
        for m in re.finditer(
            r"(?ms)^(\d{1,2})\.\s*(.+?)(?=^\d{1,2}\.|^CHAPTER|^First Schedule|^THE |\Z)", arrangement
        )
    }
    body = clean[enacted.start():]
    schedule = body.find("THE FIRST SCHEDULE")
    if schedule > 0:
        body = body[:schedule]

    starts, prev = [], 0
    for m in re.finditer(r"(?m)^(?:\d{1,3} of )?(\d{1,2})\.[ \t]+\S", body):
        if int(m.group(1)) == prev + 1:               # strictly 1, 2, 3 ... in order
            starts.append((m.start(), int(m.group(1))))
            prev = int(m.group(1))

    sections = []
    for i, (pos, number) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(body)
        content = re.sub(r"^\d{1,2}\.\s*", "", _squash(body[pos:end]))
        title = titles.get(number, "")
        sections.append(Section(
            id=f"{spec.short}-{number}", short=spec.short, act_name=spec.act_name,
            section_no=str(number), title=title, text=f"{number}. {title}.— {content}",
            year=spec.year, as_on="", source_file=spec.filename,
        ))
    return sections


def parse_act(raw: str, clean: str, spec: ActSpec) -> list[Section]:
    if spec.style == "model_law":
        return parse_model_law(raw, clean, spec)
    return parse_indiacode(raw, clean, spec)


def find_missing(sections: list[Section], spec: ActSpec) -> list[int]:
    """Section numbers we expected (1..expected_max) but did not find. Empty list = good."""
    if not spec.expected_max:
        return []
    found = {_base(s.section_no) for s in sections}
    return [n for n in range(1, spec.expected_max + 1) if n not in found]
