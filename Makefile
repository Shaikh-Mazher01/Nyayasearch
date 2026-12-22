.PHONY: cov review-pack check-reviews install parse ingest index-local run test lint ci golden ablation ablation-all ablation-vectorless ragas eval experiments monitor ui docker clean-cache

install:      ## install everything (needs a venv)
	pip install -r requirements-dev.txt

parse:        ## PDFs -> data/processed/sections.jsonl (no API keys needed)
	python -m ingestion.run_ingest --parse-only

ingest:       ## parse + embed + upload to Pinecone (or write the local index when VECTOR_BACKEND=local)
	python -m ingestion.run_ingest

index-local:  ## build data/cache/embeddings.npz without Pinecone
	python -m scripts.build_local_index

run:          ## start the API with auto-reload
	uvicorn app.main:app --reload

test:
	python -m pytest -q

lint:
	ruff check .

cov:          ## tests with a coverage report
	python -m pytest -q --cov=. --cov-report=term-missing:skip-covered

review-pack:  ## CSV for a legal reviewer: crosswalk entries that are not human-verified yet
	python -m scripts.review_pack

check-reviews: ## validate data/review/crosswalk_reviews.jsonl
	python -m scripts.check_reviews

ci: lint test check-reviews ## the same checks as .github/workflows/ci.yml (that file uses requirements-ci.txt)

golden:       ## rebuild eval/golden_questions.jsonl
	python -m eval.build_golden

ablation:     ## the 5 core rows, cold latency (cache off)
	python -m eval.run_ablation

ablation-all: ## + leave-one-out rows and the extra rows (vectorless, re-rank size, cutoff)
	python -m eval.run_ablation --all

ablation-vectorless: ## what does dropping dense search cost?
	python -m eval.run_ablation --only 4_hybrid_rerank 5_hybrid_rerank_enhanced extra_vectorless_rerank_enhanced extra_vectorless_enhanced_no_rerank

ragas:        ## RAGAS on 20 situational questions (set JUDGE_MODEL first)
	python -m eval.run_ragas

eval: ablation ragas ## both evaluations

experiments:  ## upload dataset + run LangSmith experiments
	python -m eval.langsmith_experiments --retrieval-only

monitor:
	python -m eval.monitor --hours 24

ui:
	streamlit run ui/streamlit_app.py

docker:
	docker compose up --build

clean-cache:  ## forget every cached LLM reply, re-rank score, response and local embedding
	rm -rf data/cache

bench:        ## deterministic benchmark + generated report (offline)
	python -m eval.benchmark.validate && python -m eval.benchmark.run --system deterministic && python -m eval.benchmark.report eval/benchmark/results/*.json --out eval/benchmark/results/REPORT.md

bench-api:    ## full pipeline against a running API (server needs ALLOW_CONFIG_OVERRIDES=true; set NYAYA_API_KEY if API_KEYS is on)
	python -m eval.benchmark.run --system nyaya-api --base-url http://localhost:8000 --pause 2

bench-local:  ## cold/warm timings of local components
	python -m scripts.bench_local
