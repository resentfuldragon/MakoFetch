"""URL normalization, isolated download process and MP4 verification."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

QUALITIES = ("best", "1080", "720", "480", "360")
MODES = ("auto", "yt-dlp", "pytubefix")
NO_AUDIO = "No audio track found. Try the original post or turn off Require audio for silent clips."
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Cancelled(Exception):
    pass


def normalize(raw):
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError("Paste a single video link.")
    raw = raw.strip()
    if not raw or re.search(r"[\s\\\x00-\x1f\x7f]", raw):
        raise ValueError("Use one link at a time, without spaces.")
    u = urlsplit(raw if "://" in raw else "https://" + raw)
    host = (u.hostname or "").lower()
    if u.scheme not in ("https", "http") or u.netloc.lower() != host or not host:
        raise ValueError("Paste a standard HTTPS video link.")
    h = host.removeprefix("www.")
    p = u.path.rstrip("/")
    if h == "rumble.com" and re.fullmatch(r"/(?:v[\w.-]+|embed/[\w.]+)", p, re.ASCII):
        return "Rumble", f"https://rumble.com{p}"
    if re.fullmatch(r"[a-z0-9-]+\.cdn\.rumble\.cloud", h) and re.fullmatch(r"/video/(?:[a-zA-Z0-9_-]+/)+[a-zA-Z0-9_-]+\.[a-zA-Z0-9]+\.mp4", p):
        if not p.endswith(".Faa.mp4"):
            return "Rumble", "https://" + h + p
    if h.endswith(".cdn.rumble.cloud") or (h.endswith(".rumble.com") and p.endswith(".mp4")):
        raise ValueError("Rumble media links can be silent previews. Paste the rumble.com video page instead.")
    if h in {"youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com", "youtu.be"}:
        if h == "youtu.be":
            vid = p[1:]
        elif p == "/watch":
            vid = parse_qs(u.query).get("v", [""])[0]
        else:
            match = re.fullmatch(r"/(?:shorts|live|embed|v)/([\w-]+)", p)
            vid = match[1] if match else ""
        if re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
            return "YouTube", "https://www.youtube.com/watch?v=" + vid
    if h in {"twitter.com", "mobile.twitter.com", "x.com", "mobile.x.com"}:
        m = re.fullmatch(r"/(\w+|i/web)/status(?:es)?/(\d+)(?:/video/(\d+))?", p, re.ASCII)
        if m:
            suffix = "/video/" + m[3] if m[3] else ""
            return "X", f"https://x.com/{m[1]}/status/{m[2]}{suffix}"
    if h == "redd.it" and re.fullmatch("/[a-zA-Z0-9]+", p):
        return "Reddit", f"https://www.reddit.com/comments{p}/"
    if h == "v.redd.it" and re.fullmatch("/[a-zA-Z0-9]+", p):
        return "Reddit", f"https://v.redd.it{p}/DASHPlaylist.mpd"
    if h in {"reddit.com", "old.reddit.com", "new.reddit.com", "m.reddit.com"}:
        m = re.fullmatch(r"/((?:(?:r|user)/[\w-]+/)?comments/[A-Za-z0-9]+)(?:/.*)?", p, re.ASCII)
        if m:
            return "Reddit", f"https://www.reddit.com/{m[1]}/"
        if re.fullmatch(r"/(?:r/[\w-]+/)?s/[a-zA-Z0-9]+", p, re.ASCII):
            return "Reddit", "https://www.reddit.com" + p
    raise ValueError("Use a Rumble video page, YouTube video, Reddit post or X/Twitter status.")


def expand_share(url):
    """Only follow Reddit share redirects that still resolve to allowed Reddit links."""
    class RedditRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            site, dest = normalize(urljoin(req.full_url, newurl))
            if site != "Reddit":
                raise ValueError("Use the full Reddit post URL.")
            return super().redirect_request(req, fp, code, msg, headers, dest)

    try:
        with build_opener(RedditRedirect()).open(url, timeout=12) as r:
            dest = normalize(r.geturl())[1]
            if "/comments/" in dest:
                return dest
    except (OSError, ValueError):
        pass
    raise ValueError("Open the Reddit share link in a browser and paste the full /comments/ URL.")


def runtime():
    import imageio_ffmpeg
    import nodejs_wheel
    node = Path(nodejs_wheel.__file__).parent / ("node.exe" if os.name == "nt" else "bin/node")
    ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe()).resolve()
    if not node.is_file() or not ffmpeg.is_file():
        raise RuntimeError("Missing runtime. Run the launcher with --update.")
    return str(node), str(ffmpeg)


def formats(quality):
    if quality not in QUALITIES:
        raise ValueError("Unknown quality.")
    cap = "" if quality == "best" else f"[height<=?{quality}]"
    # Never select Rumble's thumbnail timeline, even in silent-video mode.
    v = cap + "[format_id!^=timeline]"
    return f"bv{v}+ba/b{v}/bv{v}"


def command(url, quality, node, ffdir, require_audio=False):
    # Match a single public post and avoid falling through to arbitrary external embeds.
    extractors = "Rumble,RumbleEmbed,Reddit,Twitter,TwitterAmplify,TwitterCard,TwitterBroadcast,Youtube"
    if url.startswith("https://v.redd.it/") or urlsplit(url).hostname.endswith(".cdn.rumble.cloud"):
        extractors = "Generic"
    fmt = formats(quality)
    if require_audio and url.startswith("https://www.youtube.com/"):
        fmt = fmt.rsplit("/", 1)[0]
    return [
        sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-plugin-dirs",
        "--compat-options", "no-certifi", "--js-runtimes", "node:" + node,
        "--use-extractors", extractors, "--no-playlist", "--playlist-items", "1",
        "--match-filters", "!is_live & !is_upcoming", "--no-simulate",
        "--socket-timeout", "20", "--retries", "3", "--fragment-retries", "3",
        "--abort-on-unavailable-fragments", "--no-cache-dir", "--no-mtime",
        "--ffmpeg-location", str(ffdir), "--merge-output-format", "mkv",
        "-f", fmt, "-S", "res,vcodec:h264,acodec:aac",
        "--quiet", "--progress", "--newline", "--progress-delta", "0.4",
        "--no-colors", "--encoding", "utf-8", "--output", "media.%(ext)s",
        "--print", "before_dl:TITLE %(title)j",
        "--print", "after_move:FILE %(filepath)j",
        "--progress-template", "download:PROGRESS %(progress._percent_str)s|%(progress._speed_str)s|%(progress.filename)s",
        "--", url,
    ]


def run(args, folder, stop, on_line):
    if stop.is_set():
        raise Cancelled
    options = {"start_new_session": True} if os.name != "nt" else {"creationflags": NO_WINDOW}
    with subprocess.Popen(args, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                          **options) as child:
        done = threading.Event()

        def watch():
            while not done.wait(.2):
                if stop.is_set() and child.poll() is None:
                    try:
                        if os.name == "nt":
                            subprocess.run(["taskkill", "/F", "/T", "/PID", str(child.pid)],
                                           capture_output=True, creationflags=NO_WINDOW)
                        else:
                            os.killpg(child.pid, signal.SIGKILL)
                    except OSError:
                        child.kill()
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            for line in child.stdout:
                on_line(line.strip())
            status = child.wait()
        finally:
            done.set()
            watcher.join()
    if stop.is_set():
        raise Cancelled
    return status


def message(error):
    text = error.lower()
    if "requested format" in text:
        return "No video at that resolution. Try Best available."
    if "disk" in text or "space left" in text:
        return "Check free disk space and write access to your download folder."
    if any(x in text for x in ("403", "429", "sign in", "login", "bot", "private", "401", "cookies")):
        return "The site restricted access. Check that the post plays signed out, or try later."
    if "certificate" in text:
        return "TLS verification failed. Check your system clock and trusted certificates."
    if "timed out" in text:
        return "The site timed out. Check your connection and retry."
    if "unsupported url" in text or "no video" in text or "no suitable extractor" in text:
        return "No supported video on this post. Try the original video's page."
    return "Could not fetch the video. Check the link, then try the launcher with --update."


def inspect_media(ffmpeg, path):
    """Read container stream metadata using FFmpeg, without a separate ffprobe installation."""
    result = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-i", str(path)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=30, creationflags=NO_WINDOW)
    video = re.search(r"Stream #.*?Video: (\w+)([^\n]*)", result.stderr)
    audio = re.search(r"Stream #.*?Audio: (\w+)", result.stderr)
    if not video:
        raise ValueError("The download contained no readable video. Try another source.")
    size = re.search(r"\b(\d{2,5})x(\d{2,5})\b", video[2])
    return video[1], audio[1] if audio else None, int(size[2]) if size else None


def prepare_mp4(source, ffmpeg, require_audio, stop):
    video, audio, height = inspect_media(ffmpeg, source)
    if not audio and require_audio:
        raise ValueError(NO_AUDIO)
    if source.suffix == ".mp4" and video == "h264" and audio in (None, "aac"):
        return source, bool(audio), height
    out = source.parent / "finished.mp4"
    vopt = ["-c:v", "copy"] if video == "h264" else [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"]
    aopt = ["-c:a", "copy"] if audio in ("aac", None) else ["-c:a", "aac", "-b:a", "192k"]
    args = [ffmpeg, "-nostdin", "-v", "error", "-i", str(source), "-map", "0:v:0",
            "-map", "0:a:0?", *vopt, *aopt, "-movflags", "+faststart", str(out)]
    if run(args, source.parent, stop, lambda _: None):
        raise ValueError("MP4 conversion failed. Check free disk space or try a lower resolution.")
    v, a, height = inspect_media(ffmpeg, out)
    if v != "h264" or (audio and a != "aac"):
        raise ValueError("The converted MP4 failed its stream check.")
    return out, bool(a), height


def publish(source, output, title):
    # Reserve the destination exclusively, even if another instance is downloading.
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', "_", title)
    name = " ".join(name.split())[:110].strip(". ") or "Video"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        name = "_" + name
    for n in range(1, 10000):
        target = output / (name + (f" ({n})" if n > 1 else "") + ".mp4")
        try:
            target.touch(exist_ok=False)
        except FileExistsError:
            continue
        try:
            source.replace(target)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return target
    raise ValueError("Too many files with the same name.")


def youtube_failure(error, attempts):
    label = "Both YouTube tools" if attempts > 1 else "The YouTube tool"
    if "no audio track" in error:
        return NO_AUDIO
    if "403" in error or "network unavailable" in error:
        return label + " could not access the media. Check your network and try again later."
    if "requested format" in error:
        return "No suitable YouTube stream. Choose Best available and try again."
    return message(error)


def may_retry(error):
    blocked = ("429", "401", "sign in", "private", "login", "members-only", "age-restricted",
               "copyright", "not available in your country", "permission denied", "disk", "no space",
               "certificate", "unavailable in your country")
    return not any(reason in error.lower() for reason in blocked)


def download(url, quality, require_audio, output, stop, update, mode="auto"):
    if mode not in MODES:
        raise ValueError("Select a YouTube engine.")
    youtube = url.startswith("https://www.youtube.com/")
    if not youtube:
        mode = "yt-dlp"
    node, ffmpeg = runtime()
    if url.startswith("https://www.reddit.com/") and "/s/" in url and "/comments/" not in url:
        url = expand_share(url)
    with tempfile.TemporaryDirectory(prefix=".mako-", dir=output) as temp:
        folder = Path(temp)
        # yt-dlp expects a standard executable name and may not recognize the wheel filename.
        local_ff = folder / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        try:
            os.link(ffmpeg, local_ff)
        except OSError:
            shutil.copy2(ffmpeg, local_ff)
        title, error, source = "Video", "", None

        def handle(line):
            nonlocal title, error, source
            if line.startswith("TITLE "):
                title = str(json.loads(line[6:]) or "Video")
                if url.startswith("https://v.redd.it/"):
                    title = "Reddit - " + urlsplit(url).path.split("/")[1]
                update(title=title, state="Downloading")
            elif line.startswith("FILE "):
                source = Path(json.loads(line[5:])).resolve()
            elif line.startswith("PROGRESS "):
                pct, _, rest = line[9:].partition("|")
                speed, _, part = rest.partition("|")
                update(percent=float(pct.strip(" %")) if re.fullmatch(r"[0-9.]+%", pct.strip()) else None,
                       speed=speed.strip() if "/s" in speed else "", part=Path(part).suffix[1:].upper())
            elif line == "MERGING":
                update(state="Joining audio", percent=None, speed="")
            elif line.startswith("ERROR:"):
                error = line

        engines = ("yt-dlp", "pytubefix") if mode == "auto" else (mode,)
        failures = []
        for name in engines:
            source, error = None, ""
            if stop.is_set():
                raise Cancelled
            stage = folder / name
            stage.mkdir()
            if youtube:
                update(tool="PyTubeFix" if name == "pytubefix" else "yt-dlp",
                       state="Trying backup" if failures else "Finding video",
                       percent=None, speed="", part="")
            if name == "pytubefix":
                args = [sys.executable, "-u", str(Path(__file__).with_name("youtube_worker.py").resolve()),
                        url, quality, "yes" if require_audio else "no", ffmpeg]
            else:
                args = command(url, quality, node, folder, require_audio)
            code = run(args, stage, stop, handle)
            if not code and source and source.parent == stage.resolve() and source.is_file():
                if youtube:
                    try:
                        _, audio_track, _ = inspect_media(ffmpeg, source)
                        if require_audio and not audio_track:
                            raise ValueError("no audio track")
                    except ValueError as exc:
                        error = str(exc)
                    else:
                        break
                else:
                    break
            failures.append(error)
            if not may_retry(error):
                raise ValueError(message(error))
            if name != engines[-1]:
                shutil.rmtree(stage)
        else:
            if youtube:
                raise ValueError(youtube_failure(" ".join(failures).lower(), len(failures)))
            if url.startswith("https://www.reddit.com") and "authentication" in error.lower():
                raise ValueError("Reddit requested sign-in. If you have the public v.redd.it video link, paste it directly.")
            raise ValueError(message(error))
        update(state="Preparing MP4", percent=None, speed="")
        result, audio, height = prepare_mp4(source, ffmpeg, require_audio, stop)
        if quality != "best" and height and height > int(quality):
            raise ValueError("This link only provides a larger file. Choose Best available or paste the original video page.")
        if stop.is_set():
            raise Cancelled
        path = publish(result, output, title)
        update(state="Saved", percent=100, title=path.name, size=path.stat().st_size,
               audio=audio, height=height)
