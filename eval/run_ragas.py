"""Score the answers of NyayaSearch with RAGAS (tested with ragas 0.4.4).

Run from the project root:

    py -m eval.run_ragas --limit 3        # small test first
    py -m eval.run_ragas                  # 20 situational questions

What is different from the first version:
  * the answer and its retrieved contexts are saved once (results/ragas_answers.json); a re-run only repeats the
    METRICS that are still missing, it does not ask the pipeline again (that burned the same daily token quota)
  * a daily token limit (HTTP 429 "tokens per day") stops the run cleanly instead of retrying for nothing
  * the judge can be a different model/provider (JUDGE_MODEL, JUDGE_API_KEY, JUDGE_BASE_URL or --model/--judge-*),
    because a model grading its own answers is biased
  * the context text is built by the same function as the answer prompt (retrieval/context.py)
  * eval traces go to the LangSmith project "nyayasearch-eval" (RAGAS itself is never traced)

Context recall is optional: create eval/references.jsonl with lines like
    {"id": "<golden question id>", "reference": "Correct answer, checked against the Act."}
(see eval/references.example.jsonl). Without references only 3 of the 4 metrics are reported.
"""
import os

os.environ["LANGSMITH_TRACING"] = "false"          # set before the project loads .env
os.environ["RAGAS_DO_NOT_TRACK"] = "true"          # no usage analytics

import argparse
import asyncio
import json
from pathlib import Path

from eval.metrics import bootstrap_ci
from retrieval.context import context_block

HERE = Path(__file__).parent
OUT = HERE / "results" / "ragas_results.json"
ANSWERS = HERE / "results" / "ragas_answers.json"      # saved answers + contexts (gitignored)
REFERENCES = HERE / "references.jsonl"
DISCLAIMERS = ("This is general information, not legal advice.",
               "Ye sirf general jaankari hai, legal advice nahi hai.")
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")


class DailyLimitReached(Exception):
    """The provider says the daily token quota is used up. Retrying today cannot help."""


def is_daily_limit(exc: Exception) -> bool:
    text = str(exc).lower()
    return "429" in text and ("tokens per day" in text or "(tpd)" in text or "per day" in text)


def load_references() -> dict:
    if not REFERENCES.exists():
        return {}
    lines = REFERENCES.read_text(encoding="utf-8").splitlines()
    return {r["id"]: r["reference"] for r in map(json.loads, filter(str.strip, lines))}


def expected_metrics(question_id: str, references: dict) -> list[str]:
    names = ["faithfulness", "answer_relevancy", "context_precision"]
    return names + (["context_recall"] if question_id in references else [])


def missing_metrics(record: dict, expected: list[str]) -> list[str]:
    """Metrics that still have to be computed for a saved record (never counted as 0)."""
    return [m for m in expected if record.get(m) is None]


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))}


def save_json(path: Path, rows: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(list(rows.values()), indent=1, ensure_ascii=False), encoding="utf-8")


def build_metrics(settings, model: str, api_key: str, base_url: str) -> dict:
    # heavy imports live here so the helper functions above can be imported (and tested) without RAGAS installed
    import instructor
    from openai import AsyncOpenAI
    from ragas.embeddings import HuggingFaceEmbeddings
    from ragas.llms import llm_factory
    from ragas.metrics.collections import (AnswerRelevancy, ContextPrecisionWithoutReference, ContextRecall,
                                           Faithfulness)

    client = AsyncOpenAI(api_key=api_key, base_url=base_url, max_retries=3)
    llm = llm_factory(model, client=client, mode=instructor.Mode.JSON, temperature=0, max_tokens=4096)
    embeddings = HuggingFaceEmbeddings(model=settings.embedding_model)
    return {
        "faithfulness": Faithfulness(llm=llm),
        "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=embeddings, strictness=1),
        "context_precision": ContextPrecisionWithoutReference(llm=llm),
        "context_recall": ContextRecall(llm=llm),
    }


async def get_answer(row: dict, services, settings, saved_answers: dict, fresh: bool) -> dict:
    """Answer + contexts for one golden question. Reused from the saved file unless --fresh."""
    old = saved_answers.get(row["id"])
    if old and not fresh and old.get("answer") and old.get("contexts"):
        return old
    from app.config import PipelineConfig
    limit = PipelineConfig().context_chars
    result = await services.pipeline.ask(row["question"], debug=True)
    ids = (result.debug or {}).get("context_ids") or []
    contexts = [context_block(services.docstore.get(i), limit) for i in ids if services.docstore.get(i)]
    answer = result.answer
    for line in DISCLAIMERS:
        answer = answer.replace(line, "")
    record = {"id": row["id"], "question": row["question"], "answer": answer.strip(), "context_ids": ids,
              "contexts": contexts, "route": result.route, "flags": result.flags}
    if result.route == "refused" or not record["answer"] or not contexts or "llm_error" in result.flags:
        record["skipped"] = f"route={result.route} flags={result.flags}"
    return record


async def score_missing(record: dict, metrics: dict, references: dict) -> dict:
    """Computes only the metrics that are still missing. Raises DailyLimitReached when the quota is gone."""
    todo = missing_metrics(record, expected_metrics(record["id"], references))
    q, a, ctx = record["question"], record["answer"], record["contexts"]
    kwargs = {
        "faithfulness": dict(user_input=q, response=a, retrieved_contexts=ctx),
        "answer_relevancy": dict(user_input=q, response=a),
        "context_precision": dict(user_input=q, response=a, retrieved_contexts=ctx),
        "context_recall": dict(user_input=q, retrieved_contexts=ctx, reference=references.get(record["id"], "")),
    }
    errors = {}
    for name in todo:
        try:
            record[name] = float((await metrics[name].ascore(**kwargs[name])).value)
        except Exception as exc:
            if is_daily_limit(exc):
                record["errors"] = {**errors, name: str(exc)[:200]}
                raise DailyLimitReached(str(exc)[:200]) from exc
            errors[name] = str(exc)[:200]               # recorded as an error, never counted as 0
    record.pop("errors", None)
    if errors:
        record["errors"] = errors
    return record


def report(records: list) -> None:
    print("\n| metric | mean | 95% CI | questions scored |\n|---|---|---|---|")
    for name in METRICS:
        values = [r[name] for r in records if r.get(name) is not None and r[name] == r[name]]
        if values:
            ci = f"{bootstrap_ci(values)[0]:.2f}-{bootstrap_ci(values)[1]:.2f}" if len(values) >= 5 else "n<5"
            print(f"| {name} | {sum(values) / len(values):.2f} | {ci} | {len(values)} |")
    print(f"\nskipped: {sum('skipped' in r for r in records)}, with errors: {sum('errors' in r for r in records)}")
    print(f"details: {OUT}")


async def main() -> None:
    from app.config import get_settings
    from app.deps import build_services
    from eval.run_ablation import load_golden

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--type", default="situational", choices=["situational", "exact", "mapping"])
    ap.add_argument("--model", help="judge model (default: JUDGE_MODEL, else your answer model - self-grading!)")
    ap.add_argument("--judge-api-key", help="default: JUDGE_API_KEY, else GROQ_API_KEY")
    ap.add_argument("--judge-base-url", help="default: JUDGE_BASE_URL (OpenAI-compatible endpoint)")
    ap.add_argument("--pause", type=float, default=10, help="seconds between questions")
    ap.add_argument("--fresh", action="store_true", help="ask the pipeline again and recompute every metric")
    ap.add_argument("--cache-mode", choices=["off", "llm"], default="llm",
                    help="llm = reuse cached LLM calls (saves tokens); off = everything live")
    args = ap.parse_args()

    settings = get_settings()
    services = build_services(settings)
    if services.cache:
        services.cache.set_mode(args.cache_mode)
    judge_model = args.model or settings.judge_model or settings.groq_model_answer
    if judge_model == settings.groq_model_answer:
        print("WARNING: the judge is the same model that wrote the answers (self-grading bias, shared quota). "
              "Set JUDGE_MODEL / --model to a different model.", flush=True)
    metrics = build_metrics(settings, judge_model, args.judge_api_key or settings.judge_api_key or settings.groq_api_key,
                            args.judge_base_url or settings.judge_base_url)
    references = load_references()
    rows = [r for r in load_golden() if r["type"] == args.type][: args.limit]

    saved = {} if args.fresh else load_json(OUT)
    answers = {} if args.fresh else load_json(ANSWERS)

    for n, row in enumerate(rows, 1):
        old = saved.get(row["id"])
        if old and "skipped" not in old and not missing_metrics(old, expected_metrics(row["id"], references)):
            continue                                                      # fully scored already
        print(f"{n}/{len(rows)} {row['question'][:70]}", flush=True)
        try:
            record = await get_answer(row, services, settings, answers, args.fresh)
            if "skipped" in record:
                saved[row["id"]] = record
            else:
                answers[row["id"]] = {k: v for k, v in record.items() if k not in METRICS and k != "errors"}
                save_json(ANSWERS, answers)
                for name in METRICS:                                      # keep metrics we already have
                    if old and old.get(name) is not None:
                        record[name] = old[name]
                saved[row["id"]] = await score_missing(record, metrics, references)
        except DailyLimitReached as exc:
            print(f"\nDaily token limit reached: {exc}\nSaved what is done; run again later (or with another judge "
                  "model/provider). Finished metrics will not be repeated.", flush=True)
            save_json(OUT, saved)
            break
        except Exception as exc:
            saved[row["id"]] = {"id": row["id"], "errors": {"pipeline": str(exc)[:200]}}
        save_json(OUT, saved)
        await asyncio.sleep(args.pause)

    report([saved[r["id"]] for r in rows if r["id"] in saved])


if __name__ == "__main__":
    asyncio.run(main())
