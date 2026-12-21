"""LangSmith helpers.

`traced(...)` is @traceable with two safety nets:
  * big objects (indexes, models) are shown as just their class name, not dumped into the trace
  * lists are cut to the first 10 items so traces stay readable
Every step of the pipeline uses it, so one request shows up as a clean tree in LangSmith.
"""
import dataclasses
from typing import Any

from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree
from pydantic import BaseModel


def _slim(obj: Any, depth: int = 0) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj if not isinstance(obj, str) or len(obj) < 600 else obj[:600] + "..."
    if depth > 3:
        return type(obj).__name__
    if isinstance(obj, BaseModel):
        return _slim(obj.model_dump(), depth + 1)
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _slim(dataclasses.asdict(obj), depth + 1)
    if isinstance(obj, dict):
        return {str(k): _slim(v, depth + 1) for k, v in list(obj.items())[:30]}
    if isinstance(obj, (list, tuple, set)):
        return [_slim(v, depth + 1) for v in list(obj)[:10]]
    return f"<{type(obj).__name__}>"


def traced(name: str, run_type: str = "chain"):
    """Decorator: one LangSmith child run called `name`."""
    return traceable(
        name=name,
        run_type=run_type,
        process_inputs=lambda inputs: _slim(inputs),
        process_outputs=lambda outputs: _slim(outputs if isinstance(outputs, dict) else {"output": outputs}),
    )


def tag_current_run(tags: list[str] | None = None, metadata: dict | None = None) -> None:
    """Add tags / metadata to the run we are inside (no-op when tracing is off)."""
    run = get_current_run_tree()
    if run is None:
        return
    if tags:
        run.add_tags(tags)
    if metadata:
        run.add_metadata(metadata)
