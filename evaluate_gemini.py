"""Run fictional Gemini checks and record LangSmith traces from a local terminal.

Keys are entered privately and kept in this process only.
"""
import getpass
import json
import os
import time
from pathlib import Path

from langsmith import Client, get_current_run_tree, traceable, tracing_context

from agent import Event, Scheduler
from trace_langsmith import get_endpoint


def main():
    gemini_key = getpass.getpass("Gemini API key (hidden): ").strip()
    if not gemini_key:
        raise SystemExit("No Gemini key entered.")
    os.environ["REPAIR_PROVIDER"] = "gemini"
    os.environ["GEMINI_API_KEY"] = gemini_key
    os.environ.setdefault("REPAIR_MODEL", "gemini-3.5-flash-lite")
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    try:
        with tracing_context(enabled=False):
            hindi = Scheduler().process(Event(
                visit_id=10, key="1",
                message="फ्रिज ठंडा नहीं कर रहा है, मुख्य गेट के पास, शाम ४ बजे"))
        if hindi["action"] != "confirmed":
            raise RuntimeError("Hindi live check did not confirm the expected visit.")
        print("Gemini Hindi check passed.")
        smith_key = getpass.getpass("LangSmith API key for new traces (hidden): ").strip()
        if not smith_key:
            raise SystemExit("No LangSmith key entered. Gemini check completed; no traces sent.")
        client = Client(api_url=get_endpoint(), api_key=smith_key, auto_batch_tracing=False)
        next(client.list_projects(limit=1), None)
        ids = {}

        def remember(name):
            run = get_current_run_tree()
            if run:
                ids[name] = str(run.id)

        @traceable(name="gemini-repair-confirmation", client=client, run_type="chain")
        def success():
            remember("success")
            return Scheduler().process(Event(
                visit_id=1, key="1",
                message="My fridge not cooling, near Main Gate, at 9 am"))

        @traceable(name="gemini-repair-invalid-state", client=client, run_type="chain")
        def failure():
            remember("failure")
            return Scheduler().graph.invoke({"event": {"visit_id": 1, "key": "1"}})

        with tracing_context(enabled=True, client=client, project_name="repair-scheduling-demo"):
            result = success()
            if result["action"] != "confirmed":
                raise RuntimeError("English live check did not confirm the expected visit.")
            try:
                failure()
            except KeyError as exc:
                if exc.args != ("message",):
                    raise
            else:
                raise RuntimeError("Expected validation failure did not occur.")
        client.flush()
        links = {}
        for name, run_id in ids.items():
            for attempt in range(6):
                try:
                    run = client.read_run(run_id)
                    if name == "failure" and not run.error:
                        raise RuntimeError("Failure not yet recorded")
                    links[name] = client.get_run_url(run=run, project_name="repair-scheduling-demo")
                    break
                except Exception:
                    if attempt == 5:
                        raise
                    time.sleep(2)
        if set(links) != {"success", "failure"}:
            raise RuntimeError("Both trace IDs were not captured.")
        target = Path(__file__).resolve().parent.parent / "gemini_live_results.json"
        target.write_text(json.dumps({
            "model": os.environ["REPAIR_MODEL"], "hindi": hindi,
            "english": result, "private_trace_links": links
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Live checks and private traces verified. Results saved to {target}")
        print("Review and share the traces in LangSmith if needed.")
    finally:
        os.environ.pop("GEMINI_API_KEY", None)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Provider error messages can contain credential details.
        print(f"Live check failed ({type(exc).__name__}). Check key, model access and network.")
        raise SystemExit(1) from None
