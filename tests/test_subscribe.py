"""The subscribe command against a local server that streams what the API streams."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from click.testing import CliRunner

from notifer_cli.cli import cli

OLD = {"id": "1", "title": None, "message": "old", "priority": 3, "tags": None, "timestamp": "2026-12-24T09:00:00Z"}
NEW = {"id": "2", "title": "Zażółć", "message": "[new] " + "x" * 200, "priority": 1, "tags": ["db"],
       "timestamp": "2026-12-24T10:00:00Z"}
STREAM = "".join(
    f"event: {event}\r\ndata: {data}\r\n\r\n"
    for event, data in [
        ("message", json.dumps(OLD)),
        ("ready", json.dumps({"topic": "t", "message": "Connected to topic", "connection_id": "c"})),
        ("message", json.dumps(NEW, ensure_ascii=False)),
        ("ping", ""),
    ]
)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(STREAM.encode())

    def log_message(self, *args):
        pass


class SubscribeTest(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def run_cli(self, *args):
        url = f"http://127.0.0.1:{self.server.server_port}"
        result = CliRunner().invoke(cli, ["subscribe", "t", "--server", url, *args])
        self.assertEqual(result.exit_code, 0, result.output)
        return result.output

    def test_formatted_output_skips_ready_and_ping(self):
        output = self.run_cli()
        self.assertIn("P1 Zażółć", output)
        self.assertIn("[new]", output)
        self.assertNotIn("Connected to topic", output)

    def test_json_is_one_message_per_line(self):
        self.assertEqual([json.loads(line) for line in self.run_cli("--json").splitlines()], [OLD, NEW])

    def test_since_skips_older_messages(self):
        lines = self.run_cli("--json", "--since", "2026-12-24T09:30:00Z").splitlines()
        self.assertEqual([json.loads(line)["id"] for line in lines], ["2"])


if __name__ == "__main__":
    unittest.main()
