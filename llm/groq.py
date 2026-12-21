"""Groq chat models. Two sizes on purpose:
  fast   - small model for cheap helper jobs (translate, rewrite, HyDE, classify)
  answer - bigger model for the final, citation-carrying answer
temperature=0 everywhere: legal answers should not be creative."""
from dataclasses import dataclass

from langchain_groq import ChatGroq

from app.config import Settings
from cache.kv import KVCache
from cache.llm import CachedLLM


@dataclass
class LLMs:
    fast: object
    answer: object


def build_llms(settings: Settings, kv: KVCache | None = None) -> LLMs:
    """`kv` (optional) puts the persistent LLM cache in front of both models. Switch it with CacheManager.set_mode."""
    def make(model: str):
        return ChatGroq(model=model,
                        api_key=settings.groq_api_key or "missing-key",   # lets the API start; /health reports the missing key
                        temperature=0, max_retries=settings.llm_max_retries, timeout=settings.llm_timeout_s)
    fast, answer = make(settings.groq_model_fast), make(settings.groq_model_answer)
    if kv is not None:
        fast, answer = CachedLLM(fast, kv, settings.groq_model_fast), CachedLLM(answer, kv, settings.groq_model_answer)
    return LLMs(fast=fast, answer=answer)
