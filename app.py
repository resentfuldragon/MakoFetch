"""MakoFetch local UI. Run via start.bat or ./start.sh."""
from __future__ import annotations

import argparse
import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import engine

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/app.css": ("app.css", "text/css"), "/mako.svg": ("mako.svg", "image/svg+xml"),
          "/fin.svg": ("fin.svg", "image/svg+xml")}
DONE = {"Saved", "Failed", "Cancelled"}


class Downloads:
    def __init__(self, folder):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.jobs = {}
        self.lock = threading.RLock()
        self.todo = queue.Queue()
        self.worker = threading.Thread(target=self.work, daemon=True)
        self.worker.start()

    def add(self, url, quality, audio, mode="auto"):
        site, url = engine.normalize(url)
        if quality not in engine.QUALITIES or type(audio) is not bool or mode not in engine.MODES:
            raise ValueError("Check your download settings.")
        with self.lock:
            active = [j for j in self.jobs.values() if j["state"] not in DONE]
            if any(j["url"] == url for j in active):
                raise ValueError("That video is already in the queue.")
            if len(active) >= 20:
                raise ValueError("The queue is full. Wait for a video to finish.")
            key = secrets.token_hex(8)
            self.jobs[key] = dict(id=key, site=site, title=site + " video", url=url,
                                  state="Queued", mode=mode, quality=quality, require=audio, percent=None,
                                  stop=threading.Event())
            self.todo.put(key)
            return key

    def work(self):
        while (key := self.todo.get()) is not None:
            with self.lock:
                job = self.jobs.get(key)
                if not job or job["stop"].is_set():
                    continue
                job.update(state="Finding video")

            def update(**fields):
                with self.lock:
                    job.update(fields)

            try:
                engine.download(job["url"], job["quality"], job["require"], self.folder,
                                job["stop"], update, job["mode"])
            except engine.Cancelled:
                update(state="Cancelled")
            except ValueError as exc:
                update(state="Failed", error=str(exc))
            except Exception as exc:
                print("Download failed:", type(exc).__name__, file=sys.stderr)
                update(state="Failed", error="Check disk space and permissions, then update the launcher.")

    def snapshot(self):
        with self.lock:
            return dict(folder=str(self.folder), jobs=[
                {k: v for k, v in j.items() if k not in {"stop", "url"}} for j in self.jobs.values()])

    def action(self, action, data):
        if action == "/api/add":
            self.add(data.get("url"), data.get("quality"), data.get("audio"), data.get("mode", "auto"))
        elif action == "/api/folder":
            where = str(self.folder)
            if sys.platform == "win32":
                os.startfile(where)
            else:
                tool = "open" if sys.platform == "darwin" else "xdg-open"
                if not shutil.which(tool):
                    raise ValueError("Open this folder manually: " + where)
                subprocess.Popen([tool, where], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif action == "/api/clear":
            with self.lock:
                self.jobs = {k: j for k, j in self.jobs.items() if j["state"] not in DONE}
        elif action in {"/api/retry", "/api/cancel"}:
            with self.lock:
                job = self.jobs.get(str(data.get("id")))
                if not job:
                    raise ValueError("This entry has been cleared.")
                if action == "/api/retry" and job["state"] in DONE:
                    self.add(job["url"], job["quality"], job["require"], job["mode"])
                    del self.jobs[job["id"]]
                elif action == "/api/cancel" and job["state"] not in DONE:
                    job["stop"].set()
                    job.update(state="Cancelled" if job["state"] == "Queued" else "Cancelling")
        elif action != "/api/list":
            raise ValueError("Unknown action.")
        return self.snapshot()

    def close(self):
        with self.lock:
            for j in self.jobs.values():
                j["stop"].set()
        self.todo.put(None)
        self.worker.join(timeout=16)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path not in ASSETS:
            return self.send(404, b"{}")
        file, mime = ASSETS[self.path]
        body = (WEB / file).read_bytes().replace(b"__TOKEN__", self.server.token.encode())
        self.send(200, body, mime)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("X-Mako") != self.server.token
                or self.headers.get_content_type() != "application/json"):
            return self.send(403, b'{"error":"Reload MakoFetch and try again."}')
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Invalid request.")
            result = self.server.downloads.action(self.path, data)
        except (ValueError, OSError) as exc:
            return self.send(400, json.dumps({"error": str(exc)}).encode())
        self.send(200, json.dumps(result).encode())


def make_server(folder, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.host = "127.0.0.1:" + str(server.server_port)
    server.token = secrets.token_hex(24)
    server.downloads = Downloads(folder)
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MakoFetch local video downloader")
    parser.add_argument("--output", type=Path, default=Path.home() / "Downloads" / "MakoFetch")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    engine.runtime()
    with make_server(args.output.expanduser().resolve(), args.port) as server:
        address = "http://" + server.host + "/"
        print(f"MakoFetch  |  {address}\nSaving to {server.downloads.folder}\nPress Ctrl+C to quit.", flush=True)
        if not args.no_browser:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.downloads.close()
