"""Upload the golden set to LangSmith as a Dataset and run one Experiment per pipeline variant.

    python -m eval.langsmith_experiments                       # 5 core variants, answers generated
    python -m eval.langsmith_experiments --retrieval-only      # cheaper: no answers
    python -m eval.langsmith_experiments --variants 5_hybrid_rerank_enhanced full_minus_hyde --judge

Open LangSmith -> Datasets & Experiments -> nyayasearch-golden to compare the experiments side by side."""
import argparse
import asyncio

from eval.evaluators import LANGSMITH_EVALUATORS, make_faithfulness_judge
from eval.run_ablation import load_golden
from eval.variants import ALL, CORE

DATASET = "nyayasearch-golden"


def ensure_dataset(client, rows: list[dict], name: str = DATASET):
    if client.has_dataset(dataset_name=name):
        return
    client.create_dataset(dataset_name=name, description="NyayaSearch golden questions: exact / situational / mapping")
    examples = [{"inputs": {"question": r["question"]},
                 "outputs": {"gold_ids": r["gold_ids"], "type": r["type"]},
                 "metadata": {"id": r["id"], "type": r["type"], "language": r["language"]}} for r in rows]
    try:
        client.create_examples(dataset_name=name, examples=examples)
    except TypeError:                                  # older langsmith versions use separate lists
        client.create_examples(dataset_name=name, inputs=[e["inputs"] for e in examples],
                               outputs=[e["outputs"] for e in examples], metadata=[e["metadata"] for e in examples])


def make_target(pipeline, overrides: dict):
    async def target(inputs: dict) -> dict:
        r = await pipeline.ask(inputs["question"], debug=True, config_overrides=overrides)
        return {"answer": r.answer, "citation_ids": [c["id"] for c in r.citations],
                "context_ids": (r.debug or {}).get("context_ids", []), "route": r.route, "flags": r.flags}
    return target


async def main() -> None:
    from langsmith import Client, aevaluate

    from app.config import get_settings
    from app.deps import build_services

    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="*", default=list(CORE))
    ap.add_argument("--retrieval-only", action="store_true")
    ap.add_argument("--judge", action="store_true", help="add the LLM faithfulness judge")
    ap.add_argument("--dataset", default=DATASET)
    ap.add_argument("--concurrency", type=int, default=2)
    args = ap.parse_args()

    services = build_services(get_settings())
    services.pipeline.allow_overrides = True
    client = Client()
    ensure_dataset(client, load_golden(), args.dataset)

    evaluators = list(LANGSMITH_EVALUATORS)
    if args.judge:
        evaluators.append(make_faithfulness_judge(services.pipeline.deps.llm_answer, services.docstore))

    for name in args.variants:
        flags = {**ALL[name], "generate_answer": not args.retrieval_only}
        print(f"experiment: {name}", flush=True)
        await aevaluate(make_target(services.pipeline, flags), data=args.dataset, evaluators=evaluators,
                        experiment_prefix=name, max_concurrency=args.concurrency,
                        metadata={"variant": name, "config": flags, "app_version": services.settings.app_version})


if __name__ == "__main__":
    asyncio.run(main())
