"""Development Mock Server derived from PhotoStudio-Contracts (MOCK DATA ONLY)."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

FIXTURES = json.loads((Path(__file__).parent / "fixtures.json").read_text())


class MockMobileHandler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-PhotoStudio-Mock", "true")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.startswith("/api/mobile/v1/health"):
            self._send(200, {"status": "ok", "mock": True, "api_version": "v1"})
        elif self.path.startswith("/api/mobile/v1/library"):
            self._send(200, FIXTURES["library_response"])
        else:
            self._send(404, {"error": "Not mocked", "mock": True})

    def do_POST(self):
        if self.path == "/api/mobile/v1/pair":
            self._send(200, FIXTURES["pair_response"])
        else:
            self._send(404, {"error": "Not mocked", "mock": True})


if __name__ == "__main__":
    srv = HTTPServer(("127.0.0.1", 18765), MockMobileHandler)
    print("PhotoStudio Mock Server (MOCK DATA) listening on http://127.0.0.1:18765")
    srv.serve_forever()
