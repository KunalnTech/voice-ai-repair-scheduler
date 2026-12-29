"""Run the fictional repair scheduling demo without external services."""
import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from agent import CALL_MENU, Event, Scheduler, demo_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--event", help="Single JSON event instead of the built-in scenarios")
    inputs.add_argument("--samples", type=Path, help="Read events from a JSONL file")
    parser.add_argument("--output", default="results/run.json", help="Path for the local run report")
    parser.add_argument("--postgres", action="store_true", help="Write demo schedule to POSTGRES_DSN")
    parser.add_argument("--mongo", action="store_true", help="Write transcripts and decisions to MONGODB_URI")
    parser.add_argument("--trace-examples", action="store_true", help="Send fictional examples to LangSmith")
    args = parser.parse_args()
    if args.postgres and not os.getenv("POSTGRES_DSN"):
        parser.error("Set POSTGRES_DSN before using --postgres")
    if args.mongo and not os.getenv("MONGODB_URI"):
        parser.error("Set MONGODB_URI before using --mongo")
    if args.trace_examples and not os.getenv("LANGSMITH_API_KEY"):
        parser.error("Set LANGSMITH_API_KEY before using --trace-examples")
    if args.event:
        events = [Event.model_validate_json(args.event)]
    elif args.samples:
        events = [Event.model_validate_json(line) for line in
                  args.samples.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        events = demo_events()
    scheduler = Scheduler()
    if args.trace_examples:
        from trace_langsmith import run_traces
        run_traces(use_env=True)
    # Prevent accidental tracing when a shell has tracing enabled.
    from langsmith import tracing_context
    with tracing_context(enabled=False):
        results = [scheduler.process(event) for event in events]
    print("Call menu:", CALL_MENU["en"])
    for result in results:
        print(f"Visit {result['visit_id']:02} | {result['action']:<10} | {result['reason']}")
    report = scheduler.export()
    report["events"] = [event.model_dump() for event in events]
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.postgres or args.mongo:
        from storage import save_mongo, save_postgres
        run_id = str(uuid4())
        if args.postgres:
            save_postgres(report, os.environ["POSTGRES_DSN"], run_id)
        if args.mongo:
            save_mongo(report, os.environ["MONGODB_URI"], run_id)
    print(f"Report saved to {path}")


if __name__ == "__main__":
    main()
