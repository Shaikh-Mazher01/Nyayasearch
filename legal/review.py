"""Human review records. The system can prepare review material and READ sign-offs; it never writes one.

data/review/crosswalk_reviews.jsonl, one JSON object per line:
 {"entry_id": "...", "content_hash": "...", "decision": "confirmed|rejected|needs_change",
  "reviewer": {"name": "...", "qualification": "e.g. Advocate, Bar Council enrolment no. ..."},
  "official_source": {"document": "Gazette / India Code file", "page": "..."}, "date": "YYYY-MM-DD", "notes": ""}
A confirmation counts only if the hash still matches the entry's current content (an edited entry needs re-review)
and reviewer name, qualification and official source are all non-empty."""
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ReviewLog:
    records: list[dict]

    @classmethod
    def load(cls, path: Path) -> "ReviewLog":
        path = Path(path)
        if not path.exists():
            return cls([])
        return cls([json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()])

    @staticmethod
    def valid(r: dict) -> bool:
        rv, src = r.get("reviewer") or {}, r.get("official_source") or {}
        return bool(rv.get("name") and rv.get("qualification") and src.get("document") and r.get("date"))

    def latest(self, entry_id: str) -> dict | None:
        mine = [r for r in self.records if r.get("entry_id") == entry_id]
        return mine[-1] if mine else None

    def confirms(self, entry_id: str, content_hash: str) -> bool:
        r = self.latest(entry_id)
        return bool(r and r.get("decision") == "confirmed" and r.get("content_hash") == content_hash and self.valid(r))
