"""Metadata filters. The same filter object is used for BM25 (python check) and Pinecone (server side)."""
from pydantic import BaseModel


class SearchFilters(BaseModel):
    acts: list[str] | None = None        # e.g. ["BNS", "ITA"] -> search only these Acts
    include_omitted: bool = False        # omitted/repealed sections are hidden by default

    @classmethod
    def from_dict(cls, data: dict | None) -> "SearchFilters":
        if not data:
            return cls()
        acts = data.get("acts") or ([data["act"]] if data.get("act") else None)
        return cls(acts=[a.upper() for a in acts] if acts else None,
                   include_omitted=bool(data.get("include_omitted", False)))

    def allows(self, short: str, status: str) -> bool:
        if self.acts and short not in self.acts:
            return False
        return self.include_omitted or status == "in_force"

    def to_pinecone(self) -> dict | None:
        clauses = []
        if self.acts:
            clauses.append({"short": {"$in": self.acts}})
        if not self.include_omitted:
            clauses.append({"status": {"$eq": "in_force"}})
        if not clauses:
            return None
        return clauses[0] if len(clauses) == 1 else {"$and": clauses}
