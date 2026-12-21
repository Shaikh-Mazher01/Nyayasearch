"""Consistency validation of the authored benchmark against the ingested NEW-law text.
This only checks that (a) cited new-law provisions/subsections exist and (b) facts a question asserts about the new law's
wording appear in the ingested text. It never produces gold answers. Old-law (IPC/CrPC/IEA) facts cannot be checked here."""
import json
import re
import sys
from collections import Counter

from eval.benchmark.questions import ITEMS
from legal.statutes import StatuteStore

NEW = {"BNS", "BNSS", "BSA", "ITA", "RTI", "CPA", "MTA"}
TEXT_CHECKED = {"exact_lookup", "subsection_lookup", "electronic_evidence"}
NUMBER_WORDS = {"3": "three", "5": "five", "7": "seven", "10": "ten", "14": "fourteen", "2": "two"}


def validate(store: StatuteStore | None = None) -> dict:
    store = store or StatuteStore.load()
    problems = []
    ids = [i.id for i in ITEMS]
    if len(ids) != len(set(ids)):
        problems.append(("*", "duplicate ids"))
    for it in ITEMS:
        pool = []
        for ref in it.expected_provisions + it.expected_subsections + [n for _, n in it.expected_mapping]:
            act, rest = ref.split("-", 1)
            if act not in NEW:
                continue
            sec = re.match(r"[0-9A-Za-z]+", rest).group(0)
            p = store.find(act, sec)
            if p is None:
                problems.append((it.id, f"{ref}: provision not in ingested text"))
                continue
            sub = re.search(r"\(.+\)", rest)
            if sub and p.subsection(sub.group(0)) is None and "(" in rest:
                problems.append((it.id, f"{ref}: subsection not isolated"))
            pool.append(p.subsection(sub.group(0)).text if sub and p.subsection(sub.group(0)) else p.text_retrieval)
        if it.category in TEXT_CHECKED and not it.requires_old_law_text and pool:
            blob = " ".join(pool).lower()
            for f in it.key_facts:
                if "\\(" in f or "model" in f or re.fullmatch(r"\d+[A-Z]?", f):
                    continue
                if not re.search(f, blob, re.I):
                    problems.append((it.id, f"key fact /{f}/ not in ingested text"))
    return {"items": len(ITEMS), "by_category": dict(Counter(i.category for i in ITEMS)),
            "by_language": dict(Counter(i.language for i in ITEMS)),
            "review_pending": sum(i.review.status == "pending_legal_review" for i in ITEMS),
            "adjusted_after_corpus_check": [i.id for i in ITEMS if i.adjusted_after_corpus_check],
            "problems": problems}


if __name__ == "__main__":
    out = validate()
    print(json.dumps(out, indent=1))
    sys.exit(1 if out["problems"] else 0)
