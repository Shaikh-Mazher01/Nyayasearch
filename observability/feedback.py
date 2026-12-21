"""User feedback -> LangSmith.

POST /feedback gives us the run_id that /ask returned. We attach the user's thumbs up/down
to that exact trace with client.create_feedback(run_id, ...), so in LangSmith you can filter
"all traces with a thumbs-down" and read what went wrong.
A local copy is also kept in data/processed/feedback.jsonl so nothing is lost if LangSmith is down."""
import json
import logging
import time
from pathlib import Path

from guardrails.input_guard import mask_pii

log = logging.getLogger("feedback")

ALLOWED_KEYS = {"user_helpful", "wrong_section", "unclear_answer"}


class FeedbackService:
    def __init__(self, client, backup_path: Path):
        self.client = client            # langsmith.Client or None (when tracing is off)
        self.backup_path = backup_path

    def submit(self, run_id: str, key: str, score: float, comment: str | None) -> dict:
        comment = mask_pii(comment[:1000])[0] if comment else comment      # no phone / Aadhaar / email in storage
        record = {"time": time.time(), "run_id": run_id, "key": key, "score": score, "comment": comment}
        self.backup_path.parent.mkdir(parents=True, exist_ok=True)
        with self.backup_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

        if self.client is None:
            return {"stored_locally": True, "sent_to_langsmith": False, "reason": "LangSmith tracing is off"}
        try:
            self.client.create_feedback(run_id=run_id, key=key, score=score, comment=comment)
            return {"stored_locally": True, "sent_to_langsmith": True}
        except Exception as exc:                      # never fail the user because of monitoring
            log.warning("LangSmith feedback failed: %s", exc)
            return {"stored_locally": True, "sent_to_langsmith": False, "reason": str(exc)[:200]}
