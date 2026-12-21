"""Statute store: Provision records with original text kept apart from retrieval text."""
import hashlib
import json
import re
from pathlib import Path

from legal.models import Provision

ROOT = Path(__file__).resolve().parent.parent
PROVISIONS_PATH = ROOT / "data" / "statutes" / "provisions.jsonl"
_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"], 1)}


def parse_as_on(raw: str) -> str:
    """'6th October, 2025' -> '2025-10-06'. Returns '' when the text is not a clean date (never guesses)."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})\s*", raw or "")
    if not m or m.group(2).lower() not in _MONTHS:
        return ""
    return f"{int(m.group(3)):04d}-{_MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StatuteStore:
    def __init__(self, provisions: list[Provision] | None = None):
        self._by_id = {p.id: p for p in provisions or []}

    @classmethod
    def load(cls, path: Path = PROVISIONS_PATH) -> "StatuteStore":
        path = Path(path)
        if not path.exists():
            return cls()
        return cls([Provision(**json.loads(l)) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()])

    def get(self, pid: str) -> Provision | None:
        return self._by_id.get(pid.upper())

    def find(self, act: str, section: str) -> Provision | None:
        return self._by_id.get(f"{act.upper()}-{section.upper()}")

    def all(self) -> list[Provision]:
        return list(self._by_id.values())

    def acts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in self._by_id.values():
            out[p.act_short] = out.get(p.act_short, 0) + 1
        return out

    def __len__(self) -> int:
        return len(self._by_id)

    def digest(self) -> str:
        """Hash of all provision text + review state: part of the cache scope (legal-version-aware caching)."""
        h = hashlib.sha256()
        for p in sorted(self._by_id.values(), key=lambda x: x.id):
            h.update(f"{p.id}|{sha256(p.text_retrieval)}|{p.verification_status}|{p.commencement}".encode())
        return h.hexdigest()[:16]
