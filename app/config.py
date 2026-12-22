"""All settings in one place. Values come from the .env file (see .env.example).

Two kinds of settings:
  * Settings        - secrets, model names, limits (change per environment)
  * PipelineConfig  - on/off switches for every technique, so ablation runs are config changes only
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()   # copies .env into os.environ so the LangSmith and Groq libraries can see the keys

ROOT = Path(__file__).resolve().parent.parent


class PipelineConfig(BaseModel):
    """One flag per technique. Turn them off one by one to measure what each one is worth."""
    # --- query enhancement ---
    use_router: bool = True               # lookup / situational / refused
    use_citation_normaliser: bool = True  # "S. 420 IPC" -> "Section 420 Indian Penal Code"
    use_ipc_mapper: bool = True           # IPC 420 -> also search BNS 318
    use_hinglish: bool = True             # detect Hinglish and translate before searching
    use_rewrite: bool = True              # lay words -> legal words
    use_hyde: bool = True                 # hypothetical statute paragraph
    use_multi_query: bool = False         # 3 paraphrases (costs one more LLM call)
    use_corrective_retry: bool = True     # weak results -> rewrite once and search again
    use_claim_validation: bool = True     # v2: claim-level support check after the output guard (legal/claims.py)
    use_crosswalk: bool = True            # v2: crosswalk v2 statuses in mapping notes
    # --- retrieval ---
    use_bm25: bool = True
    use_dense: bool = True
    fusion: Literal["rrf", "weighted"] = "rrf"
    alpha: float = 0.5                    # only for weighted fusion: weight of dense score
    rrf_k: int = 60
    retrieve_k: int = 20                  # hits taken from each retriever
    use_rerank: bool = True
    final_k: int = 6                      # sections given to the LLM
    grade_threshold: float = -2.0         # re-ranker score below this = "weak results"
    generate_answer: bool = True          # False = stop after retrieval (cheap retrieval-only evaluation)
    # --- re-ranker cost and context quality (starting values: measure them with the ablation rows) ---
    rerank_candidates: int = 12           # only the top N fused hits go to the (slow, CPU) cross-encoder
    rerank_chars: int = 1200              # characters of each section the cross-encoder reads
    rerank_margin: float | None = 6.0     # drop sections scoring more than this below the best one (None = off)
    min_context: int = 3                  # ...but always keep at least this many sections
    context_chars: int = 3000             # characters per section given to the answer model (see retrieval/context.py)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    app_version: str = "2.1.0"

    # LLM (Groq). Model names change over time: check console.groq.com/docs/models
    groq_api_key: str = ""
    groq_model_fast: str = "openai/gpt-oss-20b"       # router, rewrite, HyDE, translation
    groq_model_answer: str = "qwen/qwen3.8-27b"       # final answer (Preview on Groq: switch to openai/gpt-oss-120b for production)

    # Vector DB (Pinecone, serverless)
    pinecone_api_key: str = ""
    pinecone_index: str = "nyayasearch"
    pinecone_namespace: str = "acts"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    # "pinecone" = managed cloud index; "local" = numpy matrix on disk (no network, fine for ~1.4k sections)
    vector_backend: Literal["pinecone", "local"] = "pinecone"

    # Local models
    embedding_model: str = "BAAI/bge-small-en-v1.5"      # 384 dimensions
    embedding_dim: int = 384
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Monitoring (the LangSmith library reads these straight from the environment)
    langsmith_tracing: bool = False
    langsmith_project: str = "nyayasearch-dev"

    # Caching (see docs/CACHING.md).  off = nothing | llm = cache LLM calls | full = llm + response + semantic cache
    cache_mode: Literal["off", "llm", "full"] = "full"
    cache_ttl_hours: float = 24 * 14            # 0 = never expires
    semantic_cache_backend: Literal["embedding", "lexical"] = "embedding"   # lexical = no vectors at all
    semantic_cache_threshold: float = 0.94      # cosine similarity (embedding backend)
    lexical_cache_threshold: float = 0.85       # Jaccard similarity of word sets (lexical backend)

    # Evaluation only: judge model for RAGAS (a DIFFERENT model than the answer model avoids self-grading)
    judge_model: str = ""
    judge_api_key: str = ""
    judge_base_url: str = "https://api.groq.com/openai/v1"

    # API safety
    admin_api_key: str = ""              # needed for /ingest and /metrics. Empty = those routes are locked.
    rate_limit_per_minute: int = 30
    max_question_chars: int = 1000
    cors_origins: str = "http://localhost:8501"          # comma separated
    trusted_proxy_header: str = ""                      # e.g. "x-forwarded-for" ONLY behind your own reverse proxy
    trusted_proxy_hops: int = 1                         # proxies you control: the client is the Nth address from the RIGHT
    api_keys: str = ""                                   # optional, comma separated: protects /ask, /ask/stream and the /v1 research routes
    request_deadline_s: float = 45.0                    # overall budget for one /ask
    llm_timeout_s: float = 20.0
    llm_max_retries: int = 1
    allow_config_overrides: bool = False                 # let a request change PipelineConfig / bypass the cache (eval only)
    max_upload_mb: int = 120                             # /ingest PDF size limit
    stream_draft_tokens: bool = False                    # True = /ask/stream also sends UNCHECKED draft tokens (flagged draft)

    legal_aid_text: str = (
        "For advice on your own case, please speak to a lawyer or to your District Legal "
        "Services Authority (free legal aid, see nalsa.gov.in)."
    )

    @property
    def raw_dir(self) -> Path:
        return ROOT / "data" / "raw"

    @property
    def cache_dir(self) -> Path:
        return ROOT / "data" / "cache"

    @property
    def processed_dir(self) -> Path:
        return ROOT / "data" / "processed"

    @property
    def sections_path(self) -> Path:
        return self.processed_dir / "sections.jsonl"

    @property
    def provisions_path(self) -> Path:
        return ROOT / "data" / "statutes" / "provisions.jsonl"

    @property
    def crosswalk_path(self) -> Path:
        return ROOT / "data" / "mappings" / "crosswalk_v2.json"

    @property
    def mapping_path(self) -> Path:
        return ROOT / "data" / "mappings" / "section_map.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
