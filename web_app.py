"""Local browser interface and example call-event webhook."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pydantic import ValidationError

from agent import CALL_MENU, DETAIL_MENU, Event, Scheduler, demo_events

PAGE = Path(__file__).with_name("dashboard.html")


class DemoHandler(BaseHTTPRequestHandler):
    scheduler = Scheduler()

    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/state":
            self.send_json(200, self.scheduler.export())
        elif self.path == "/examples":
            self.send_json(200, {"menu": CALL_MENU, "detail_menu": DETAIL_MENU,
                                 "events": [e.model_dump() for e in demo_events()]})
        else:
            self.send_json(404, {"error": "Unknown route"})

    def do_POST(self):
        if self.path == "/reset":
            type(self).scheduler = Scheduler()
            self.send_json(200, self.scheduler.export())
        elif self.path == "/call-events":
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16384:
                    raise ValueError("Expected a small JSON event")
                event = Event.model_validate_json(self.rfile.read(size))
                from langsmith import tracing_context
                with tracing_context(enabled=False):
                    result = self.scheduler.process(event)
                self.send_json(200, {"result": result, "state": self.scheduler.export()})
            except (ValueError, ValidationError) as exc:
                self.send_json(400, {"error": str(exc)})
        else:
            self.send_json(404, {"error": "Unknown route"})


if __name__ == "__main__":
    print("Repair scheduling dashboard: http://127.0.0.1:8765", flush=True)
    HTTPServer(("127.0.0.1", 8765), DemoHandler).serve_forever()
