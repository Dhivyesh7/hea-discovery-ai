"""Minimal in-process ASGI client used when httpx (Starlette's TestClient dependency) is not installed."""
from __future__ import annotations

import json as _json
from urllib.parse import urlencode

import anyio


class Response:
    def __init__(self, status, headers, body):
        self.status_code = status
        self.headers = {k.decode().lower(): v.decode() for k, v in headers}
        self.content = body

    @property
    def text(self):
        return self.content.decode("utf-8", "replace")

    def json(self):
        return _json.loads(self.content)


class ASGIClient:
    def __init__(self, app):
        self.app = app

    def request(self, method, path, params=None, json=None):
        body = b"" if json is None else _json.dumps(json).encode()
        qs = urlencode(params or {}).encode()
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
                 "path": path, "raw_path": path.encode(), "query_string": qs, "root_path": "",
                 "headers": [(b"host", b"testserver"), (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
                 "client": ("127.0.0.1", 1234), "server": ("testserver", 80)}
        out = {"status": None, "headers": [], "body": b""}
        sent = {"done": False}

        async def run():
            finished = anyio.Event()

            async def receive():
                if not sent["done"]:
                    sent["done"] = True
                    return {"type": "http.request", "body": body, "more_body": False}
                # Like a real client, stay connected until the whole response has been sent.
                # (Returning a disconnect immediately makes streamed/file responses abort early.)
                await finished.wait()
                return {"type": "http.disconnect"}

            async def send(msg):
                if msg["type"] == "http.response.start":
                    out["status"] = msg["status"]
                    out["headers"] = msg.get("headers", [])
                elif msg["type"] == "http.response.body":
                    out["body"] += msg.get("body", b"")
                    if not msg.get("more_body", False):
                        finished.set()

            await self.app(scope, receive, send)
            finished.set()

        anyio.run(run)
        return Response(out["status"], out["headers"], out["body"])

    def get(self, path, params=None):
        return self.request("GET", path, params=params)

    def post(self, path, json=None):
        return self.request("POST", path, json=json)
