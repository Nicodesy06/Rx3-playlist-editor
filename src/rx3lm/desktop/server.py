"""Local server behind the desktop window.

Listens on 127.0.0.1 only, on a random port, and answers only requests that
carry the per-launch token. Opens a native window (pywebview) when available,
otherwise the default browser; in browser mode it exits shortly after the page
stops sending heartbeats.
"""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import drives, paths, service

TOKEN = secrets.token_urlsafe(24)
VERSION = "0.3.0-alpha.2"
_window = None
_last_ping = time.time()


class Jobs:
    """One long operation at a time (install, key download, sync)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"id": 0, "state": "idle"}

    def start(self, kind: str, fn, *args) -> dict:
        with self.lock:
            if self.state.get("state") == "running":
                raise service.ServiceError("Un'altra operazione è in corso.")
            job_id = self.state["id"] + 1
            self.state = {"id": job_id, "kind": kind, "state": "running", "progress": 0.0,
                          "message": "Avvio…", "result": None, "error": None}

        def progress(value: float, message: str) -> None:
            with self.lock:
                if self.state["id"] == job_id:
                    self.state.update(progress=round(value, 3), message=message)

        def run() -> None:
            try:
                result = fn(*args, progress)
                with self.lock:
                    self.state.update(state="done", progress=1.0, result=result)
            except service.ServiceError as exc:
                with self.lock:
                    self.state.update(state="error", error=str(exc))
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                with self.lock:
                    self.state.update(state="error", error=f"Errore imprevisto: {exc}")

        threading.Thread(target=run, daemon=True).start()
        return dict(self.state)

    def get(self) -> dict:
        with self.lock:
            return dict(self.state)


JOBS = Jobs()


def _dialog(kind: str) -> str | None:
    if _window is None:
        return None
    import webview  # type: ignore
    if kind == "folder":
        res = _window.create_file_dialog(webview.FOLDER_DIALOG)
    else:
        res = _window.create_file_dialog(webview.OPEN_DIALOG,
                                         file_types=("rekordbox XML (*.xml)", "All files (*.*)"))
    return res[0] if res else None


def handle(route: str, body: dict):
    global _last_ping
    if route == "ping":
        _last_ping = time.time()
        return {"ok": True}
    if route == "hello":
        return {"version": VERSION, "native": _window is not None,
                "has_module": paths.prebuilt_hook() is not None}
    if route == "drives":
        return {"drives": drives.find_drives()}
    if route == "drive":
        return service.drive_info(body["path"])
    if route == "key":
        return service.key_status()
    if route == "key/download":
        return JOBS.start("key", lambda progress: service.download_key(progress))
    if route == "install":
        return JOBS.start("install", lambda progress: service.install(
            body["path"], body["firmware"], body["playlists"], bool(body.get("keyshift")), progress))
    if route == "job":
        return JOBS.get()
    if route == "remove":
        return service.remove(body["path"])
    if route == "quick":
        return service.set_quick(body["path"], body["playlists"])
    if route == "xml/find":
        return {"files": service.find_collection_xml()}
    if route == "sync/plan":
        return service.sync_plan(body["path"], body["xml"], body.get("resolutions"))
    if route == "sync/apply":
        return service.sync_apply(body["path"], body["xml"], body.get("resolutions"))
    if route == "reveal":
        service.reveal(body["path"])
        return {"ok": True}
    if route == "dialog":
        return {"path": _dialog(body.get("kind", "xml")), "native": _window is not None}
    raise KeyError(route)


class Handler(BaseHTTPRequestHandler):
    server_version = "rx3lm"

    def log_message(self, *args):  # quiet
        pass

    def _send(self, code: int, payload: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        url = urlparse(self.path)
        name = url.path.lstrip("/") or "index.html"
        if name == "index.html" and parse_qs(url.query).get("t", [""])[0] != TOKEN:
            return self._send(403, "Apri l'app RX3 Library Manager.".encode(), "text/plain; charset=utf-8")
        f = (paths.ui_dir() / name).resolve()
        if paths.ui_dir().resolve() not in f.parents or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != TOKEN:
            return self._send(403, b'{"error":"forbidden"}', "application/json")
        route = urlparse(self.path).path.removeprefix("/api/")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            result = handle(route, body)
            self._send(200, json.dumps(result, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        except service.ServiceError as exc:
            self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        except KeyError as exc:
            self._send(404, json.dumps({"error": f"unknown: {exc}"}).encode(), "application/json")
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send(500, json.dumps({"error": f"Errore imprevisto: {exc}"}, ensure_ascii=False).encode(),
                       "application/json; charset=utf-8")


def serve(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/index.html?t={TOKEN}"


def _watchdog(httpd) -> None:
    while True:
        time.sleep(5)
        if time.time() - _last_ping > 45:
            httpd.shutdown()
            os._exit(0)


def main(argv: list[str] | None = None) -> int:
    global _window
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in argv:
        assert (paths.ui_dir() / "index.html").is_file(), "UI missing"
        print("ui ok;", "module", "present" if paths.prebuilt_hook() else "MISSING")
        paths.use_toolkit()
        import app.runtime.build  # type: ignore  # noqa: F401
        from app.firmware import key_source  # type: ignore
        key_source.load_source()                         # bundled key_source.json
        import importlib
        for module in ("cryptography", "pycdlib", "inflate64", "certifi", "ssl", "bz2"):
            importlib.import_module(module)              # what download + build need
        import certifi
        assert Path(certifi.where()).is_file(), "CA bundle missing"
        print("toolkit ok; key download and image build dependencies ok")
        return 0 if paths.prebuilt_hook() else 1
    httpd, url = serve(int(os.environ.get("RX3LM_PORT", "0")))
    if "--print-url" in argv:
        print(url, flush=True)
    if "--browser" not in argv and "--headless" not in argv:
        try:
            import webview  # type: ignore
            _window = webview.create_window("RX3 Library Manager", url, width=1040, height=720,
                                            min_size=(820, 600), background_color="#0b0b0c")
            webview.start()
            httpd.shutdown()
            return 0
        except Exception:  # noqa: BLE001 - no native webview: use the browser
            _window = None
    if "--headless" not in argv:
        webbrowser.open(url)
        threading.Thread(target=_watchdog, args=(httpd,), daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
