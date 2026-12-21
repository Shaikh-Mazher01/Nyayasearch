"""Turns text into vectors (dense retrieval). Runs locally with sentence-transformers.
The model is loaded the first time it is needed, so the API starts fast and tests need no download."""
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, model_name: str, cache_size: int = 2048):
        self.model_name = model_name
        self._model = None
        self._query_cache: dict = {}          # same query text -> same vector, no need to run the model again
        self._cache_size = cache_size

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        return self.model.encode(texts, batch_size=batch_size, normalize_embeddings=True).tolist()

    def embed_query(self, text: str, is_hypothetical: bool = False) -> list[float]:
        """BGE models want a prefix on short search queries, but NOT on document-like text.
        A HyDE paragraph is document-like, so it is embedded without the prefix."""
        use_prefix = "bge" in self.model_name.lower() and not is_hypothetical
        key = (text, use_prefix)
        if key in self._query_cache:
            return self._query_cache[key]
        vector = self.model.encode([(BGE_QUERY_PREFIX if use_prefix else "") + text],
                                   normalize_embeddings=True)[0].tolist()
        if len(self._query_cache) >= self._cache_size:
            self._query_cache.pop(next(iter(self._query_cache)))      # drop the oldest entry
        self._query_cache[key] = vector
        return vector
