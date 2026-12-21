"""Crosswalk v2: old law <-> new law with status, reason, references and an honest verification ladder.

  unverified      candidate only (or machine checks failed)
  machine_checked the NEW-law side exists in the ingested text and heading similarity passed. NOT a legal verification.
  human_verified  a reviewer record (legal/review.py) matches the entry's current content hash.
`human_verified` cannot be set from this module's data file: load() recomputes it from review records only."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from enhancement.section_mapper import split_ref
from legal.review import ReviewLog

ROOT = Path(__file__).resolve().parent.parent
CROSSWALK_PATH = ROOT / "data" / "mappings" / "crosswalk_v2.json"

OLD_ACTS = {"IPC": "BNS", "CRPC": "BNSS", "IEA": "BSA"}
OLD_NAMES = {"IPC": "Indian Penal Code, 1860", "CRPC": "Code of Criminal Procedure, 1973", "IEA": "Indian Evidence Act, 1872"}


def content_hash(e: dict) -> str:
    core = {k: e.get(k) for k in ("old", "new", "status", "reason")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


@dataclass
class Entry:
    data: dict

    def __getattr__(self, name):
        try:
            return self.data[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    @property
    def label(self) -> str:
        old = f"{self.data['old']['act']} {self.data['old']['ref']}" if self.data.get("old") else "(none)"
        new = ", ".join(f"{n['act']} {n['ref']}" for n in self.data["new"]) or "(none)"
        return f"{old} -> {new}"


class Crosswalk:
    def __init__(self, entries: list[dict], reviews: ReviewLog | None = None, meta: dict | None = None):
        self.meta = meta or {}
        self.reviews = reviews or ReviewLog([])
        self.entries: list[Entry] = []
        for e in entries:
            e = dict(e)
            e["content_hash"] = content_hash(e)
            level = e.get("verification_status", "unverified")
            if level == "human_verified":                      # never trusted from file
                level = "machine_checked" if e.get("machine_passed") else "unverified"
            if self.reviews.confirms(e["id"], e["content_hash"]):
                level = "human_verified"
            e["verification_status"] = level
            self.entries.append(Entry(e))
        self._by_id = {e.id: e for e in self.entries}

    @classmethod
    def load(cls, path: Path = CROSSWALK_PATH, reviews_path: Path | None = None) -> "Crosswalk":
        path = Path(path)
        if not path.exists():
            return cls([])
        blob = json.loads(path.read_text(encoding="utf-8"))
        rp = reviews_path or ROOT / "data" / "review" / "crosswalk_reviews.jsonl"
        return cls(blob["entries"], ReviewLog.load(rp), blob.get("_meta"))

    def get(self, entry_id: str) -> Entry | None:
        return self._by_id.get(entry_id)

    # old -> new ---------------------------------------------------------------
    def to_new(self, old_act: str, ref: str) -> list[Entry]:
        act = old_act.upper()
        sec, sub = split_ref(ref)
        out = []
        for e in self.entries:
            o = e.data.get("old")
            if not o or o["act"] != act:
                continue
            o_sec, o_sub = split_ref(o["ref"])
            if o_sec == sec and (not sub or o_sub == sub or not o_sub):
                out.append(e)
        if sub:                                               # exact subsection wins over the section's entries
            exact = [e for e in out if split_ref(e.data["old"]["ref"])[1] == sub]
            return exact or out
        return out

    # new -> old ---------------------------------------------------------------
    def to_old(self, new_act: str, ref: str) -> list[Entry]:
        act = new_act.upper()
        sec, sub = split_ref(ref)
        out = []
        for e in self.entries:
            for n in e.data["new"]:
                n_sec, n_sub = split_ref(n["ref"])
                if n["act"] == act and n_sec == sec and (not sub or not n_sub or n_sub == sub):
                    out.append(e)
                    break
        return out

    def coverage(self) -> dict:
        from collections import Counter
        by_act = Counter((e.data["old"] or {}).get("act", "NEW") for e in self.entries)
        return {"entries": len(self.entries), "by_old_act": dict(by_act),
                "by_status": dict(Counter(e.status for e in self.entries)),
                "by_verification": dict(Counter(e.verification_status for e in self.entries))}

    def digest(self) -> str:
        h = hashlib.sha256()
        for e in sorted(self.entries, key=lambda x: x.id):
            h.update(f"{e.id}|{e.content_hash}|{e.verification_status}".encode())
        return h.hexdigest()[:16]
