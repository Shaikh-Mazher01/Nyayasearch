"""Ask one question from the terminal, without starting the API. Great for debugging.

    python -m scripts.ask_cli "What is Section 318 of BNS?"
    python -m scripts.ask_cli "my landlord is not returning my deposit" --debug
    python -m scripts.ask_cli "..." --off hyde rewrite        # switch techniques off, see what changes
"""
import argparse
import asyncio
import json

from app.config import get_settings
from app.deps import build_services


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--off", nargs="*", default=[], help="techniques to disable: router normaliser hyde rewrite bm25 dense rerank ...")
    args = ap.parse_args()

    names = {"normaliser": "use_citation_normaliser", "mapper": "use_ipc_mapper"}
    overrides = {names.get(o, f"use_{o}"): False for o in args.off}
    services = build_services(get_settings())
    services.pipeline.allow_overrides = True
    r = await services.pipeline.ask(args.question, debug=args.debug, config_overrides=overrides)
    print(f"\nroute={r.route}  language={r.language}  {r.latency_ms} ms  flags={r.flags}\n")
    print(r.answer)
    for c in r.citations:
        print(f"  - [{c['id']}] {c['act_name']} Section {c['section_no']}: {c['title']}")
    if args.debug:
        print("\n" + json.dumps(r.debug, indent=1, ensure_ascii=False, default=str))
    print(f"\nrun_id: {r.run_id}")


if __name__ == "__main__":
    asyncio.run(main())
