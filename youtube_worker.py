"""A separate, cancellable YouTube engine using PyTubeFix's public API."""
from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError


def height(stream):
    if stream.height:
        return int(stream.height)
    match = re.match(r"(\d+)p", stream.resolution or "")
    return int(match[1]) if match else 0


def choose(streams, quality, require_audio):
    """Pick a progressive file or a compatible video/audio pair under the cap."""
    cap = None if quality == "best" else int(quality)
    available = [s for s in streams if not s.is_live and not s.is_otf]
    sound = max((s for s in available if s.type == "audio"),
                key=lambda s: (s.is_default_audio_track, not s.is_drc,
                               s.subtype == "mp4", s.bitrate or 0), default=None)
    videos = [s for s in available if s.type == "video" and
              (cap is None or 0 < height(s) <= cap)]
    if not videos:
        raise ValueError("requested format unavailable")
    if sound is None and require_audio:
        videos = [s for s in videos if s.includes_audio_track]
        if not videos:
            raise ValueError("no audio track")
    video = max(videos, key=lambda s: (height(s), s.includes_audio_track,
                                        (s.video_codec or "").startswith("avc"),
                                        getattr(s, "fps", 0) or 0, s.bitrate or 0))
    return video, None if video.includes_audio_track else sound


def transfer(stream, filename):
    path = Path(filename).resolve()
    result = stream.download(output_path=str(path.parent), filename=path.name, timeout=20,
                             max_retries=1, skip_existing=False)
    if not result or not path.is_file() or not path.stat().st_size:
        raise ValueError("empty transfer")
    if not stream.is_sabr and stream.filesize and path.stat().st_size != stream.filesize:
        raise ValueError("incomplete transfer")
    return path


def save(video, sound, ffmpeg):
    picture = transfer(video, "picture." + ("mp4" if video.subtype == "mp4" else "webm"))
    if sound is None:
        return picture
    track = transfer(sound, "sound." + ("m4a" if sound.subtype == "mp4" else "webm"))
    out = Path("paired.mkv").resolve()
    print("MERGING", flush=True)
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(picture), "-i", str(track),
                    "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", str(out)],
                   check=True, capture_output=True)
    return out


def main(url, quality, require_audio, ffmpeg):
    from pytubefix import YouTube
    socket.setdefaulttimeout(20)
    last = 0.0

    def progress(stream, chunk, remaining):
        nonlocal last
        now = time.monotonic()
        if now - last < .35 and remaining > 0:
            return
        last = now
        total = stream.filesize
        if total:
            pct = min(100, max(0, (total - remaining) * 100 / total))
            print(f"PROGRESS {pct:.1f}%||stream.{stream.type}", flush=True)

    yt = YouTube(url, on_progress_callback=progress, allow_oauth_cache=False)
    video, audio = choose(yt.streams, quality, require_audio == "yes")
    print("TITLE " + json.dumps(yt.title), flush=True)
    result = save(video, audio, ffmpeg)
    print("FILE " + json.dumps(str(result)), flush=True)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Exception as exc:
        # Keep signed stream URLs and third-party tracebacks out of the UI.
        if isinstance(exc, HTTPError):
            reason = f"HTTP {exc.code}"
        elif isinstance(exc, (TimeoutError, socket.timeout)):
            reason = "timed out"
        elif isinstance(exc, URLError):
            reason = "network unavailable"
        elif isinstance(exc, ValueError) and str(exc) in (
                "requested format unavailable", "no audio track", "incomplete transfer", "empty transfer"):
            reason = str(exc)
        else:
            reason = type(exc).__name__
        print("ERROR: " + reason, flush=True)
        sys.exit(1)
