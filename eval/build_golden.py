"""Builds eval/golden_questions.jsonl  (100 questions: 40 exact-section, 40 situational, 20 old->new mapping).

    python -m eval.build_golden

exact + mapping questions are generated from the parsed Acts and the mapping table (so the answer key can
never drift from the data). situational ones are hand written in situational_questions.py.
Every gold id is asserted to exist, so a re-parse that loses a section fails loudly here.
"""
import json
from pathlib import Path

from app.config import get_settings
from eval.situational_questions import SITUATIONAL
from retrieval.docstore import DocStore

OUT = Path(__file__).parent / "golden_questions.jsonl"

# (act short, section no, question template)  - mixed phrasing on purpose
EXACT = [
    ("BNS", "303", "What is Section 303 of BNS?"), ("BNS", "318", "Explain section 318 of the Bharatiya Nyaya Sanhita"),
    ("BNS", "316", "BNS 316"), ("BNS", "103", "What is the punishment under section 103 BNS?"),
    ("BNS", "101", "Section 101 of BNS"), ("BNS", "100", "what does BNS section 100 say"),
    ("BNS", "115", "What is Section 115 of the Bharatiya Nyaya Sanhita?"), ("BNS", "117", "BNS section 117"),
    ("BNS", "63", "What is section 63 BNS?"), ("BNS", "64", "Explain sec 64 of BNS"),
    ("BNS", "74", "Section 74 of BNS"), ("BNS", "75", "What does S. 75 BNS say?"),
    ("BNS", "78", "BNS section 78"), ("BNS", "79", "What is Section 79 of BNS?"),
    ("BNS", "85", "Explain section 85 of the BNS"), ("BNS", "80", "BNS 80"),
    ("BNS", "309", "What is Section 309 of BNS?"), ("BNS", "310", "Section 310 BNS"),
    ("BNS", "308", "What is Section 308 of BNS?"), ("BNS", "356", "BNS section 356"),
    ("BNSS", "173", "What is Section 173 of BNSS?"), ("BNSS", "35", "BNSS section 35"),
    ("BNSS", "482", "Explain section 482 of the Bharatiya Nagarik Suraksha Sanhita"), ("BNSS", "480", "BNSS 480"),
    ("BNSS", "183", "What does section 183 of BNSS say?"), ("BNSS", "528", "Section 528 BNSS"),
    ("ITA", "66C", "What is Section 66C of the IT Act?"), ("ITA", "66D", "Explain section 66D of the Information Technology Act"),
    ("ITA", "66E", "IT Act section 66E"), ("ITA", "67", "What is s. 67 of the IT Act?"),
    ("ITA", "43", "Section 43 of the Information Technology Act"),
    ("RTI", "6", "What is section 6 of the RTI Act?"), ("RTI", "7", "RTI Act section 7"),
    ("RTI", "8", "Explain section 8 of the Right to Information Act"), ("RTI", "19", "What does section 19 of the RTI Act say?"),
    ("CPA", "35", "What is Section 35 of the Consumer Protection Act?"), ("CPA", "69", "Consumer Protection Act section 69"),
    ("CPA", "89", "Explain section 89 of the Consumer Protection Act"),
    ("MTA", "11", "What is section 11 of the Model Tenancy Act?"), ("MTA", "21", "Model Tenancy Act section 21"),
]

# (question, [gold ids]) - how real users ask about old law numbers
MAPPING = [
    ("What is the BNS equivalent of IPC 420?", "IPC", "420"), ("IPC 302 ab kaunsa section hai?", "IPC", "302"),
    ("Which BNS section replaced section 379 IPC", "IPC", "379"), ("What is IPC 406 called now?", "IPC", "406"),
    ("Section 498A IPC is now which section?", "IPC", "498A"), ("IPC 376 ka naya section kya hai?", "IPC", "376"),
    ("What is the new section for IPC 354D?", "IPC", "354D"), ("IPC 506 in BNS?", "IPC", "506"),
    ("Which section of BNS corresponds to IPC 307?", "IPC", "307"), ("IPC 304B ab BNS mein kaunsa hai?", "IPC", "304B"),
    ("What is the BNS equivalent of IPC 392?", "IPC", "392"), ("IPC 499 corresponds to which BNS section?", "IPC", "499"),
    ("New section for IPC 323?", "IPC", "323"), ("IPC 509 in BNS is which section?", "IPC", "509"),
    ("What replaced IPC 304A?", "IPC", "304A"),
    ("What is the BNSS equivalent of CrPC 438?", "CRPC", "438"), ("CrPC 154 ab kaunsa section hai?", "CRPC", "154"),
    ("Which BNSS section replaced CrPC 41?", "CRPC", "41"), ("CrPC 125 is now which section of BNSS?", "CRPC", "125"),
    ("What is CrPC 482 called in BNSS?", "CRPC", "482"),
]


def build() -> list[dict]:
    settings = get_settings()
    ds = DocStore.load(settings.sections_path)
    import json as _json
    mapping = _json.loads(settings.mapping_path.read_text(encoding="utf-8"))
    rows: list[dict] = []

    for short, no, question in EXACT:
        gold = f"{short}-{no}"
        rows.append({"type": "exact", "language": "en", "question": question, "gold_ids": [gold]})
    for question, old, no in MAPPING:
        block = mapping[old]
        gold = [f"{block['new_act']}-{n}" for n in block["map"][no]]
        lang = "hinglish" if any(w in question.lower() for w in ("ab ", "ka naya", "kya hai", "kaunsa")) else "en"
        rows.append({"type": "mapping", "language": lang, "question": question, "gold_ids": gold})
    for question, lang, gold in SITUATIONAL:
        rows.append({"type": "situational", "language": lang, "question": question, "gold_ids": gold})

    missing = sorted({g for r in rows for g in r["gold_ids"] if ds.get(g) is None})
    assert not missing, f"gold ids missing from the parsed data: {missing}"
    for i, r in enumerate(rows, 1):
        r["id"] = f"q{i:03d}"
    return rows


if __name__ == "__main__":
    rows = build()
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    kinds = {k: sum(r["type"] == k for r in rows) for k in ("exact", "situational", "mapping")}
    print(f"wrote {len(rows)} questions {kinds} -> {OUT}")
