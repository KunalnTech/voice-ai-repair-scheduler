"""Upload two fictional LangSmith traces after the user enters their key."""
import getpass
import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from langsmith import Client, get_current_run_tree, traceable, tracing_context
from langsmith.utils import LangSmithError

from agent import Event, Scheduler

PROJECT = "repair-scheduling-demo"


def get_endpoint():
    configured = Path(__file__).with_name("langsmith_endpoint.txt")
    if configured.exists():
        return configured.read_text(encoding="utf-8").strip()
    return os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")


def get_key(use_env=False):
    if use_env and os.getenv("LANGSMITH_API_KEY"):
        return os.environ["LANGSMITH_API_KEY"].strip()
    if os.name == "nt":
        input("Copy your LangSmith API key, then press Enter to read it from the clipboard: ")
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
            capture_output=True, text=True, check=True)
        return result.stdout.strip()
    configured = os.getenv("LANGSMITH_API_KEY")
    if configured:
        return configured.strip()
    return getpass.getpass("LangSmith API key (hidden): ").strip()


def access_denied(exc):
    return any(value in str(exc).lower() for value in ("403", "401", "forbidden", "unauthorized"))


def check_connection(client):
    try:
        next(client.list_projects(limit=1), None)
    except LangSmithError as exc:
        if access_denied(exc):
            raise SystemExit(
                "LangSmith denied access. Copy the full API key again and check that "
                "it belongs to your workspace and region. No traces were sent."
            ) from None
        raise SystemExit("Could not connect to LangSmith. Check your connection and try again.") from None


@contextmanager
def offline_model_settings():
    keys = ("REPAIR_MODEL", "REPAIR_PROVIDER", "GEMINI_API_KEY")
    saved = {key: os.environ[key] for key in keys if key in os.environ}
    for key in keys:
        os.environ.pop(key, None)
    try:
        yield
    finally:
        for key in keys:
            os.environ.pop(key, None)
        os.environ.update(saved)


def run_traces(use_env=False):
    # These legacy examples are deliberately offline and must not change the
    # provider selected for subsequent events in the same process.
    with offline_model_settings():
        return _run_traces(use_env)


def _run_traces(use_env=False):
    key = get_key(use_env=use_env)
    if not key:
        raise SystemExit("No key entered. No traces were sent.")
    if len(key) < 20 or any(char.isspace() for char in key):
        raise SystemExit("The clipboard does not look like an API key. Copy the full key and try again.")
    # Keep these examples offline apart from LangSmith trace delivery.
    client = Client(api_url=get_endpoint(), api_key=key, auto_batch_tracing=False)
    check_connection(client)
    ids = {}

    def remember(name):
        run = get_current_run_tree()
        if run:
            ids[name] = str(run.id)

    @traceable(name="repair-confirmation-success", client=client, run_type="chain")
    def successful():
        remember("success")
        event = Event(visit_id=1, key="1",
                      message="Problem: fridge not cooling; landmark: Main Gate; slot: 09:00")
        return Scheduler().process(event)

    @traceable(name="repair-invalid-state-failure", client=client, run_type="chain")
    def failed():
        remember("failure")
        # An intentionally malformed state exercises a real graph failure.
        return Scheduler().graph.invoke({"event": {"visit_id": 1, "key": "1"}})

    with tracing_context(enabled=True, client=client, project_name=PROJECT):
        result = successful()
        if result["action"] != "confirmed":
            raise RuntimeError("The success example did not confirm the visit.")
        try:
            failed()
        except KeyError as exc:
            if exc.args != ("message",):
                raise
        else:
            raise RuntimeError("The failure example unexpectedly succeeded.")
    client.flush()

    links = {}
    for name, run_id in ids.items():
        for attempt in range(6):
            try:
                run = client.read_run(run_id)
                if name == "failure" and not run.error:
                    raise RuntimeError("The failure trace has not recorded its error yet.")
                links[name] = client.get_run_url(run=run, project_name=PROJECT)
                break
            except LangSmithError as exc:
                if access_denied(exc):
                    raise SystemExit(
                        "LangSmith denied access while verifying traces. Check the workspace "
                        "and region for this key, then try again."
                    ) from None
                if attempt == 5:
                    raise
                time.sleep(2)
            except Exception:
                if attempt == 5:
                    raise
                time.sleep(2)
    if set(links) != {"success", "failure"}:
        raise RuntimeError("Both trace IDs were not captured. Check LangSmith.")
    target = Path(__file__).with_name("results") / "langsmith_trace_links.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(links, indent=2), encoding="utf-8")
    for name, url in links.items():
        print(f"{name}: {url}")
    print(f"Verified links saved to {target}")
    return links


if __name__ == "__main__":
    run_traces()
