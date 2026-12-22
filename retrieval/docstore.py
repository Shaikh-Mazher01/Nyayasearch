"""The local source of truth for section text (data/processed/sections.jsonl).

Pinecone only stores vectors + small metadata. Full text lives here, so
  * GET /section/{act}/{no} works without any LLM or vector call
  * BM25 is built from this file
  * long text never hits Pinecone's metadata size limit
"""
import json
from collections import Counter
from pathlib import Path

from ingestion.models import Section


class DocStore:
    def __init__(self, sections: list[Section] | None = None):
        self._by_id: dict[str, Section] = {}
        self._fingerprint: tuple[int, int] | None = None
        for s in sections or []:
            self._by_id[s.id] = s

    @classmethod
    def load(cls, path: Path) -> "DocStore":
        if not Path(path).exists():
            return cls()
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        return cls([Section(**json.loads(l)) for l in lines if l.strip()])

    def save(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with Path(path).open("w", encoding="utf-8") as f:
            for s in self._by_id.values():
                f.write(s.model_dump_json() + "\n")

    def get(self, section_id: str) -> Section | None:
        return self._by_id.get(section_id)

    def find(self, short: str, section_no: str) -> Section | None:
        return self._by_id.get(f"{short.upper()}-{section_no.upper()}")

    def add_many(self, sections: list[Section]) -> None:
        for s in sections:
            self._by_id[s.id] = s
        self._fingerprint = None

    def fingerprint(self) -> tuple[int, int]:
        """(number of sections, total characters): cheap corpus version for cache scopes, recomputed only after a change."""
        if self._fingerprint is None:
            self._fingerprint = (len(self._by_id), sum(len(s.text) for s in self._by_id.values()))
        return self._fingerprint

    def remove_act(self, short: str) -> int:
        gone = [i for i, x in self._by_id.items() if x.short == short.upper()]
        for i in gone:
            del self._by_id[i]
        self._fingerprint = None
        return len(gone)

    def all(self) -> list[Section]:
        return list(self._by_id.values())

    def acts(self) -> dict[str, int]:
        return dict(Counter(s.short for s in self._by_id.values()))

    def __len__(self) -> int:
        return len(self._by_id)
