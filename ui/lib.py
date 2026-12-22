"""Shared UI helpers: API client and status labelling. No Streamlit import, so it is unit-testable."""
import json
import os
from pathlib import Path

import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
RESULTS = Path(__file__).resolve().parents[1] / "eval/benchmark/results"

BADGES = {  # label + colour + plain meaning; the UI never shows a bare "verified"
    "human_verified": ("HUMAN VERIFIED", "green", "A named reviewer confirmed this against the official text."),
    "machine_checked": ("MACHINE-CHECKED ONLY", "orange", "Automated consistency checks passed. NOT legal verification."),
    "unverified": ("UNVERIFIED", "red", "Candidate only. Needs legal review."),
}


def badge(status: str) -> str:
    label, colour, _ = BADGES.get(status, BADGES["unverified"])
    return f":{colour}-badge[{label}]"


def badge_help(status: str) -> str:
    return BADGES.get(status, BADGES["unverified"])[2]


class Api:
    def __init__(self, base: str = API_URL, client: httpx.Client | None = None):
        self.base = base.rstrip("/")
        self.c = client or httpx.Client(timeout=30, headers={"X-API-Key": os.environ["API_KEY"]} if os.getenv("API_KEY") else {})

    def get(self, path: str, **params):
        r = self.c.get(self.base + path, params={k: v for k, v in params.items() if v not in (None, "")})
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message") or r.json().get("detail")
            except Exception:
                msg = r.text[:200]
            raise ApiError(r.status_code, str(msg))
        return r.json()

    def post(self, path: str, body: dict):
        r = self.c.post(self.base + path, json=body)
        if r.status_code >= 400:
            raise ApiError(r.status_code, r.text[:200])
        return r.json()


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def load_results() -> list[dict]:
    """Real benchmark result files only. Nothing is fabricated if none exist."""
    out = []
    for p in sorted(RESULTS.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({"file": p.name, "meta": d["meta"], "aggregate": d["runs"][0]["aggregate"]})
        except Exception:
            continue
    return out
