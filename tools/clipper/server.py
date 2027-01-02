"""The clip-and-review page, for this computer only: `make clipper-up`.

It answers on 127.0.0.1 and to requests naming that address, so another site can't reach
it by pointing its own name here. A change also has to come from a page of ours. Text from
recipe pages is only ever shown as text.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tools.clipper.accept import AcceptError
from tools.clipper.page import Source, from_page, from_text
from tools.clipper.store import NotNow, Store
from tools.fetch_source import FetchError, fetch

PORT = int(os.environ.get("CLIPPER_PORT", "9081"))
STATIC = Path(__file__).resolve().parent / "static"
LIMIT = 2_000_000  # bytes in a request
PAGES = {
    "/": ("index.html", "text/html"), "/clip": ("clip.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"), "/clip.js": ("clip.js", "text/javascript"),
    "/bookmark.js": ("bookmark.js", "text/javascript"), "/style.css": ("style.css", "text/css"),
}  # fmt: skip
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def source_from(body: dict) -> Source:
    """What was sent: a page from the bookmark, pasted text, or a link to read."""
    if isinstance(body.get("page"), dict):
        return from_page(body["page"])
    text, url = str(body.get("text") or "").strip(), str(body.get("url") or "").strip()
    if text:
        return from_text(text, url)
    if not url.startswith("https://"):
        raise NotNow("Give a link that starts with https://, or paste the recipe.")
    found, _ = fetch(url)
    return from_text(found, url)


class Handler(BaseHTTPRequestHandler):
    store: Store
    server_version = "recipe-clipper"
    sys_version = ""

    def log_message(self, *args) -> None:  # the terminal stays readable
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: object) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False).encode(), "application/json")

    def _ours(self) -> bool:
        """Whether the request names this server and, for a change, comes from its page."""
        hosts = {f"{h}:{self.server.server_address[1]}" for h in ("127.0.0.1", "localhost")}
        host = self.headers.get("Host", "")
        if host not in hosts:
            return False
        return self.command == "GET" or self.headers.get("Origin") == f"http://{host}"

    def do_GET(self) -> None:
        if not self._ours():
            return self._json(403, {"error": "This page answers only on this computer."})
        path = self.path.split("?")[0]
        if path in PAGES:
            name, kind = PAGES[path]
            return self._send(200, (STATIC / name).read_bytes(), kind)
        parts = path.strip("/").split("/")
        try:
            if parts == ["api", "clips"]:
                return self._json(200, {"clips": self.store.all()})
            if parts == ["api", "house"]:
                return self._json(200, {"folders": self.store.house().folders})
            if len(parts) == 3 and parts[:2] == ["api", "clips"]:
                clip = self.store.get(parts[2])
                return self._json(200, clip | {"review": self.store.review(clip)})
        except KeyError:
            pass
        self._json(404, {"error": "There is nothing here."})

    def do_POST(self) -> None:
        if not self._ours() or self.headers.get_content_type() != "application/json":
            self.close_connection = True
            return self._json(403, {"error": "This page takes changes only from itself."})
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 0 < size <= LIMIT:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self.close_connection = True
            return self._json(400, {"error": "That couldn't be read, or is too long."})
        try:
            self._json(200, self._act(self.path.strip("/").split("/"), body))
        except KeyError:
            self._json(404, {"error": "There is no such recipe."})
        except (NotNow, FetchError, AcceptError) as error:
            self._json(409, {"error": str(error)})

    def _act(self, parts: list[str], body: dict) -> dict:
        if parts == ["api", "clips"]:
            return self.store.add(source_from(body))
        if len(parts) != 4 or parts[:2] != ["api", "clips"]:
            raise KeyError(self.path)
        clip_id, action = parts[2:]
        if action == "keep":
            fields = (str(body.get(k) or "") for k in ("text", "folder", "slug"))
            return self.store.keep(clip_id, *fields)
        if action == "again":
            text = body.get("source")
            return self.store.again(clip_id, None if text is None else str(text), str(body.get("note") or ""))
        if action == "accept":
            return self.store.accept(clip_id)
        if action == "discard":
            return self.store.discard(clip_id)
        raise KeyError(action)


def serve(store: Store, port: int = PORT) -> ThreadingHTTPServer:
    handler = type("ClipHandler", (Handler,), {"store": store})
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def main() -> int:
    try:
        store = Store()
        server = serve(store)
    except OSError as error:
        print(f"The clipper can't start on port {PORT}: {error.strerror}.", file=sys.stderr)
        return 1
    store.resume()
    threading.Thread(target=store.run, daemon=True).start()
    print(f"Clip and review recipes at http://127.0.0.1:{PORT}  (Ctrl-C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
