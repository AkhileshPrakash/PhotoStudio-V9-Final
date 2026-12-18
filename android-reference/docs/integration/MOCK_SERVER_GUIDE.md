# PhotoStudio Local Development Mock Server Guide

## Purpose
For offline UI development and CI testing without a live Ubuntu desktop controller, PhotoStudio provides two strictly isolated mock mechanisms:
1. **In-App `ContractMockDesktopApiClient`** (`core/network/.../DesktopApiClient.kt`):
   - Activated only via **Developer Mock Mode (Fixtures Only)** on `PcControllerScreen`.
   - Explicitly sets `isMockClient = true`, `mock = true`, `controllerVersion = "mock-only"`, and `deviceId = "mob_mock001"`.
   - Displays a visible `PC Mock` badge in the top app bar and **never** poses as a live Ubuntu desktop connection.
2. **Loopback MockWebServer Tests** (`core/network/.../ContractMockDesktopApiClientTest.kt`):
   - Exercises real `HttpDesktopApiClient` HTTP serialization, headers, `offset >= 0` chunk guards, `401`/`403`/`429` error handling, and `OkHttpClientFactory` TLS pinning against `okhttp3.mockwebserver`.

## Safety Boundaries
- `PinnedOkHttpRegistry` permits cleartext HTTP **only** for loopback addresses (`127.0.0.1` / `localhost` / `::1`) and rejects cleartext HTTP on all LAN/WAN hosts.
- When running an external local Python mock server on `http://127.0.0.1:18765`, include `X-PhotoStudio-Mock: true` in responses and never commit mock tokens or test fixtures as production credentials.

## Example Local Python Test Mock Server (Loopback Only)
```python
from http.server import BaseHTTPRequestHandler, HTTPServer
import json

class MockHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/mobile/v1/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-PhotoStudio-Mock", "true")
            self.end_headers()
            self.wfile.write(json.dumps({
                "status": "ok",
                "mock": True,
                "api_version": "v1",
                "controller_version": "mock-only"
            }).encode())
            return
        self.send_response(404)
        self.end_headers()

HTTPServer(("127.0.0.1", 18765), MockHandler).serve_forever()
```
