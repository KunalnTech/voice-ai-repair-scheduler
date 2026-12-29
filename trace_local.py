"""Capture real LangGraph node updates for a success and an intentional failure."""
import json
from pathlib import Path
from langsmith import tracing_context

from agent import Event, Scheduler


def main():
    traces = []
    good = Event(visit_id=1, key="1",
                 message="Problem: fridge not cooling; landmark: Main Gate; slot: 09:00")
    for name, payload in [
        ("successful_confirmation", {"event": good.model_dump()}),
        # Deliberately malformed graph state to demonstrate a failed node.
        ("invalid_graph_state", {"event": {"visit_id": 1, "key": "1"}}),
    ]:
        trace = {"name": name, "input": payload, "updates": []}
        try:
            with tracing_context(enabled=False):
                for update in Scheduler().graph.stream(payload, stream_mode="updates"):
                    trace["updates"].append(update)
            trace["status"] = "success"
        except Exception as exc:
            trace["status"] = "failed"
            trace["error"] = {"type": type(exc).__name__, "message": str(exc)}
        traces.append(trace)
    path = Path(__file__).with_name("results") / "local_traces.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(traces, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Local graph traces saved to {path}")


if __name__ == "__main__":
    main()
