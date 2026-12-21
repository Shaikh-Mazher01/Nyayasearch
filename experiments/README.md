# Experiments (not part of the application)

Early scratch scripts from before the project was structured. They are kept for history only and are
not imported by the app, the tests or CI.

| file | what it was |
|---|---|
| `simple_rag1.py` | first dense-only RAG over `sections.jsonl` |
| `rag2.py`, `rag3.py` | BM25 / hybrid / re-rank experiments built on `simple_rag1.py` |
| `verify_section.py` | quick count of parsed sections per Act |

Run them from the **project root** (they read `data/processed/sections.jsonl` relative to it), for example
`python experiments/verify_section.py`.
