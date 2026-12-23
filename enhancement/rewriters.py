"""The three LLM query-enhancement techniques used in the pipeline, one small function each.

  rewrite_query  - lay words -> legal words           ("landlord not returning deposit" -> "refund of security deposit")
  hyde           - write a fake statute paragraph and search with THAT (lay text matches legal text better)
  multi_query    - 3 paraphrases, all searched, results fused
Each returns a safe fallback if the LLM fails, so a Groq hiccup never breaks the whole request."""
import json
import re

from llm import prompts
from observability.tracing import traced


async def _ask(llm, template, **vars) -> str:
    msg = await llm.ainvoke(template.invoke(vars))
    return str(msg.content).strip()


@traced("query_rewriter")
async def rewrite_query(llm, question: str) -> str:
    try:
        return (await _ask(llm, prompts.REWRITE, question=question)).strip('"') or question
    except Exception:
        return question


@traced("corrective_rewriter")
async def corrective_rewrite(llm, question: str, previous: str) -> str:
    try:
        return (await _ask(llm, prompts.CORRECTIVE_REWRITE, question=question, previous=previous)).strip('"') or question
    except Exception:
        return question


@traced("hyde")
async def hyde(llm, question: str) -> str | None:
    try:
        return await _ask(llm, prompts.HYDE, question=question) or None
    except Exception:
        return None


def parse_json_list(text: str) -> list[str]:
    """LLMs sometimes wrap JSON in ``` fences or add a sentence. Find the first [...] and parse it."""
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        return [str(x).strip() for x in json.loads(m.group(0)) if str(x).strip()]
    except json.JSONDecodeError:
        return []


@traced("multi_query")
async def multi_query(llm, question: str) -> list[str]:
    try:
        return parse_json_list(await _ask(llm, prompts.MULTI_QUERY, question=question))[:3]
    except Exception:
        return []
