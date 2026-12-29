"""Exercise the YouTube engines without depending on an external video or credentials."""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import engine
import youtube_worker as yt

URL = "https://www.youtube.com/watch?v=abcdefghijk"


def clip(h=360, combined=False):
    return SimpleNamespace(type="video", height=h, includes_audio_track=combined,
                           is_otf=False, is_live=False, bitrate=12000, video_codec="avc1")


def sound(original=True):
    return SimpleNamespace(type="audio", is_default_audio_track=original, is_drc=False,
                           is_live=False, is_otf=False, subtype="mp4", bitrate=128000)


class TestSelection(unittest.TestCase):
    def test_cap_and_combined_preference(self):
        combined = clip(360, True)
        high = clip(1080)
        a = sound()
        streams = [high, clip(), combined, sound(False), a]
        self.assertEqual(yt.choose(streams, "720", True), (combined, None))
        self.assertEqual(yt.choose(streams, "best", True), (high, a))
        with self.assertRaisesRegex(ValueError, "format"):
            yt.choose([high, a], "480", True)

    def test_missing_audio(self):
        video = clip()
        with self.assertRaisesRegex(ValueError, "no audio"):
            yt.choose([video], "best", True)
        self.assertEqual(yt.choose([video], "best", False), (video, None))

    def test_skip_private_and_throttled(self):
        for error in ["Private video", "sign in", "HTTP 429", "permission denied"]:
            self.assertFalse(engine.may_retry(error))
        self.assertTrue(engine.may_retry("requested format not available"))

    def test_no_silent_fallback(self):
        cmd = engine.command(URL, "720", "node", ".", True)
        self.assertEqual(cmd[cmd.index("-f")+1].count("/"), 1)

    def test_manual_engine(self):
        with tempfile.TemporaryDirectory() as temp, patch("engine.run", return_value=1) as run:
            with self.assertRaises(ValueError):
                engine.download(URL, "best", True, Path(temp), threading.Event(),
                                lambda **kw: None, "pytubefix")
            self.assertEqual(run.call_count, 1)
            self.assertTrue(run.call_args.args[0][2].endswith("youtube_worker.py"))

    def test_cancel_before_fallback(self):
        with tempfile.TemporaryDirectory() as temp, patch("engine.run", side_effect=engine.Cancelled) as run:
            with self.assertRaises(engine.Cancelled):
                engine.download(URL, "best", True, Path(temp), threading.Event(), lambda **kw: None)
            self.assertEqual(run.call_count, 1)
            self.assertFalse(list(Path(temp).iterdir()))


# Replace only metadata discovery in the worker. The actual PyTubeFix Stream class
# performs HTTP downloads against the loopback server, then FFmpeg muxes both tracks.
FIXTURE = """
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import pytubefix
from pytubefix.monostate import Monostate
from youtube_worker import main
def local_video(url, on_progress_callback, **kwargs):
    class Video:
        title = 'Two tracks'
        streams = []
    for info in json.loads(sys.argv[2]):
        state = Monostate(on_progress_callback, None, title=Video.title)
        Video.streams.append(pytubefix.Stream(info, state, '', ''))
    return Video()
pytubefix.YouTube = local_video
main(*sys.argv[3:])
"""


class TestLocalTransfer(unittest.TestCase):
    def test_http_download_pair_convert_publish(self):
        ff = engine.runtime()[1]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            command = [ff, "-v", "error", "-f", "lavfi", "-i"]
            subprocess.run([*command, "color=c=teal:s=320x180:r=10:d=1", "-c:v", "libx264",
                            str(root / "v.mp4")], check=True)
            subprocess.run([*command, "anullsrc=d=1", "-c:a", "aac", str(root / "a.m4a")], check=True)
            files = {"/v": (root / "v.mp4").read_bytes(), "/a": (root / "a.m4a").read_bytes()}
            requested = set()

            class Media(BaseHTTPRequestHandler):
                def do_GET(self):
                    key = self.path.split("?")[0]
                    requested.add(key)
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(files[key])))
                    self.end_headers()
                    self.wfile.write(files[key])

                def log_message(self, *args):
                    pass

            with ThreadingHTTPServer(("127.0.0.1", 0), Media) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                streams = []
                for key, tag, mime in [("/v", 134, 'video/mp4; codecs="avc1.4D400C"'),
                                       ("/a", 140, 'audio/mp4; codecs="mp4a.40.2"')]:
                    streams.append(dict(url=f"http://127.0.0.1:{server.server_port}{key}?test=1",
                                        itag=tag, mimeType=mime, contentLength=len(files[key]),
                                        is_otf=False, bitrate=12000, approxDurationMs="1000",
                                        lastModified="0", height=180 if key == "/v" else None))
                actual = engine.run
                events = []

                def local_run(args, folder, stop, callback):
                    if args[1:3] == ["-m", "yt_dlp"]:
                        callback("ERROR: unable to download video data: HTTP Error 403")
                        return 1
                    if args[0] == sys.executable and args[2].endswith("youtube_worker.py"):
                        args = [sys.executable, "-u", "-c", FIXTURE, args[2], json.dumps(streams), *args[3:]]
                    return actual(args, folder, stop, callback)

                try:
                    with patch("engine.run", side_effect=local_run):
                        engine.download(URL, "360", True, root, threading.Event(),
                                        lambda **kw: events.append(kw))
                finally:
                    server.shutdown()
                self.assertEqual(requested, {"/a", "/v"})
                self.assertEqual([e["tool"] for e in events if "tool" in e], ["yt-dlp", "PyTubeFix"])
                self.assertEqual(events[-1]["state"], "Saved")
                final = root / "Two tracks.mp4"
                self.assertEqual(engine.inspect_media(ff, final), ("h264", "aac", 180))
                subprocess.run([ff, "-v", "error", "-xerror", "-i", str(final),
                                "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], check=True)
                self.assertFalse(list(root.glob(".mako-*")))
