"""Offline checks. Do not depend on public posts, live APIs or credentials."""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import app
import engine


class TestLinks(unittest.TestCase):
    def test_single_video(self):
        for raw, expected in [
            ("https://rumble.com/v123-a-title.html?ref=test", "https://rumble.com/v123-a-title.html"),
            ("rumble.com/embed/v1abc/", "https://rumble.com/embed/v1abc"),
            ("youtu.be/abcdefghij_?si=foo", "https://www.youtube.com/watch?v=abcdefghij_"),
            ("youtube.com/shorts/qwertyuiop3", "https://www.youtube.com/watch?v=qwertyuiop3"),
            ("youtube.com/watch?v=abcdefghijk&list=test", "https://www.youtube.com/watch?v=abcdefghijk"),
            ("twitter.com/a/status/123?s=20", "https://x.com/a/status/123"),
            ("x.com/a/status/123/video/2", "https://x.com/a/status/123/video/2"),
            ("old.reddit.com/r/example/comments/abc/my_post/", "https://www.reddit.com/r/example/comments/abc/"),
            ("redd.it/abc", "https://www.reddit.com/comments/abc/"),
            ("v.redd.it/qwer", "https://v.redd.it/qwer/DASHPlaylist.mpd"),
            ("www.reddit.com/r/example/s/abc", "https://www.reddit.com/r/example/s/abc"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(engine.normalize(raw)[1], expected)

    def test_reject(self):
        for url in ["https://rumble.com@localhost/vtest", "file:///tmp/test.mp4",
                    "youtube.com.evil.test/watch?v=abcdefghijk", "https://localhost",
                    "x.com:8443/test/status/123", "youtube.com/playlist?list=abc", None,
                    "v.redd.it/foo/../../", "x.com/a/status/123\n--exec", "rumble.com/c/test"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                engine.normalize(url)

    def test_skip_timeline(self):
        with self.assertRaisesRegex(ValueError, "silent previews"):
            engine.normalize("https://hugh.cdn.rumble.cloud/video/s8/2/a/file.Faa.mp4")
        self.assertIn("timeline", engine.formats("best"))

    def test_command(self):
        cmd = engine.command("https://rumble.com/vclip.html", "720", "node", ".")
        self.assertEqual(cmd[-2], "--")
        self.assertIn("--no-playlist", cmd)
        self.assertIn("height<=?720", cmd[cmd.index("-f") + 1])
        with self.assertRaises(ValueError):
            engine.formats("invalid")


class TestMedia(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.stop = threading.Event()

    def test_names(self):
        for i in range(2):
            part = self.folder / "x"
            part.write_bytes(str(i).encode())
            saved = engine.publish(part, self.folder, "hello")
            self.assertEqual(saved.name, ["hello.mp4", "hello (2).mp4"][i])
        self.assertEqual((self.folder / "hello.mp4").read_bytes(), b"0")
        part.write_bytes(b"test")
        self.assertEqual(engine.publish(part, self.folder, "../../file").parent, self.folder)
        part.write_bytes(b"test")
        self.assertEqual(engine.publish(part, self.folder, "CON").name, "_CON.mp4")

    def test_streams(self):
        node, ff = engine.runtime()
        subprocess.run([node, "--version"], check=True, capture_output=True)
        cmd = [ff, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=10:d=0.4"]
        silent = self.folder / "silent.mp4"
        subprocess.run([*cmd, "-c:v", "libx264", str(silent)], check=True)
        with self.assertRaisesRegex(ValueError, "No audio"):
            engine.prepare_mp4(silent, ff, True, self.stop)
        self.assertFalse(engine.prepare_mp4(silent, ff, False, self.stop)[1])
        source = self.folder / "input.mkv"
        subprocess.run([*cmd, "-f", "lavfi", "-i", "anullsrc=d=0.4", "-c:v", "mpeg4",
                        "-c:a", "pcm_s16le", str(source)], check=True)
        path, audio, height = engine.prepare_mp4(source, ff, True, self.stop)
        self.assertTrue(audio)
        self.assertEqual(height, 90)
        self.assertEqual(engine.inspect_media(ff, path), ("h264", "aac", 90))

    def test_cancel_process(self):
        timer = threading.Timer(.3, self.stop.set)
        timer.start()
        with self.assertRaises(engine.Cancelled):
            engine.run([sys.executable, "-c", "import time; time.sleep(5)"],
                       self.folder, self.stop, lambda _: None)
        timer.join()

    def test_queue(self):
        busy = threading.Event()
        def mock_download(url, quality, audio, output, stop, update, mode):
            busy.set()
            stop.wait(5)
            raise engine.Cancelled
        with patch("app.engine.download", mock_download):
            downloads = app.Downloads(self.folder)
            try:
                downloads.add("x.com/user/status/1", "best", True)
                self.assertTrue(busy.wait(2))
                with self.assertRaisesRegex(ValueError, "already"):
                    downloads.add("twitter.com/user/status/1", "best", True)
                key = downloads.add("rumble.com/vclip", "best", True)
                state = downloads.action("/api/cancel", {"id": key})
                self.assertEqual(state["jobs"][-1]["state"], "Cancelled")
                self.assertNotIn("url", state["jobs"][0])
                self.assertEqual(len(downloads.action("/api/clear", {})["jobs"]), 1)
            finally:
                downloads.close()

    def test_local_request_guards(self):
        with app.make_server(self.folder) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                for origin, token, expected in [("https://example.com", server.token, 403),
                                                 ("http://" + server.host, "bad", 403),
                                                 ("http://" + server.host, server.token, 200)]:
                    conn = HTTPConnection(server.host, timeout=5)
                    conn.request("POST", "/api/list", body="{}", headers={
                        "Content-Type": "application/json", "Origin": origin, "X-Mako": token})
                    res = conn.getresponse()
                    self.assertEqual(res.status, expected)
                    json.loads(res.read())
                    conn.close()
            finally:
                server.shutdown()
                server.downloads.close()
