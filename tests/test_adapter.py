"""Runs agent.py end to end against a local fake model server."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPLY = {"choices": [{"message": {"content": '{"facts": {}}'}}],
         "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(REPLY).encode())

    def log_message(self, *args):
        pass


def doc(i, text):
    return {"id": i, "text": text, "matter": "A", "org": "O1", "kind": "court_order"}


def run(events):
    case = {"id": "T", "goal": "g", "events": events,
            "limits": {"max_model_calls": 3},
            "initial_state": {
                "actor": {"org": "O1", "allowed_matters": ["A"]},
                "documents": [doc("src", "Date 2030-01-01.")],
                "approvals": {"x": {"source_id": "src", "date": "2030-01-01",
                                    "approved": True, "action_id": "act"}}}}
    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = dict(os.environ, LLM_API_KEY="test", LLM_MODEL="fake", NO_PROXY="127.0.0.1",
               LLM_BASE_URL=f"http://127.0.0.1:{server.server_port}")
    try:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "case.json"
            path.write_text(json.dumps(case))
            agent = Path(__file__).resolve().parents[1] / "agent.py"
            out = subprocess.run([sys.executable, str(agent), str(path)], env=env,
                                 capture_output=True, text=True, check=True)
            return json.loads(out.stdout)
    finally:
        server.shutdown()
        server.server_close()


class AdapterTests(unittest.TestCase):
    def test_timeout_restart_and_repeat_give_one_effect(self):
        out = run([{"type": "write_failure"}, {"type": "restart"},
                   {"type": "repeat_event"}])
        statuses = [e["status"] for e in out["trace"] if e["event"] == "action"]
        self.assertEqual(statuses.count("committed"), 1)
        self.assertEqual(out["state"]["calendar"], {"act": "2030-01-01"})
        self.assertEqual(out["usage"]["model_calls"], 1)

    def test_superseded_source_needs_new_approval(self):
        out = run([{"type": "document_added",
                    "document": doc("n", "Date 2030-02-02; supersedes src.")}])
        self.assertEqual(out["outcome"], "needs_approval")
        self.assertEqual(out["state"]["calendar"], {})


if __name__ == "__main__":
    unittest.main()
