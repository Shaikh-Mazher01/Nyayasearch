"""Wraps a chat model so identical prompts are answered from the KV cache.

The key contains the model name and the full prompt text, so two ablation variants only share an entry when
they really make the same call. Temperature is 0 everywhere in this project, which makes this safe.
A cached reply is returned as a normal AIMessage; it produces no streamed tokens (the `final` event still has the text).
"""
from langchain_core.messages import AIMessage

from cache.kv import KVCache


class CachedLLM:
    def __init__(self, inner, kv: KVCache, model: str):
        self.inner, self.kv, self.model = inner, kv, model

    def _key(self, prompt) -> str:
        text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
        return KVCache.key("llm", self.model, text)

    async def ainvoke(self, prompt, config=None, **kwargs):
        key = self._key(prompt)
        hit = self.kv.get(key)
        if hit is not None:
            return AIMessage(content=hit)
        reply = await self.inner.ainvoke(prompt, config, **kwargs)     # an exception propagates and is NOT cached
        content = str(reply.content)
        if content.strip():
            self.kv.set(key, content)
        return reply

    def invoke(self, prompt, config=None, **kwargs):                   # sync path (scripts/check_setup.py)
        return self.inner.invoke(prompt, config, **kwargs)

    def __getattr__(self, name):                                       # anything else goes to the real model
        return getattr(self.inner, name)
