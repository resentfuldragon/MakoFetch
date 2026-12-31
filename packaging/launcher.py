"""Desktop entry point for the installed MakoFetch.

The installers bundle a private Python runtime with every dependency, so this
launcher never installs anything on start. It runs the unchanged app.py service
and adds what a double-click app needs:

* one running copy: a second start reopens the browser on the running service;
* no terminal: output goes to a log file in the user data folder;
* an idle exit once the browser tab has been closed and no download is running;
* ``--update``: a safe, user-level update of the download engines (yt-dlp and
  PyTubeFix) from PyPI into a separate folder that is tested before use and can
  be reset with ``--reset-engine``. The installed files are never modified.

Nothing here contacts the MakoFetch repository.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_NAME = "MakoFetch"
IDLE_SECONDS = 300
# Only these packages are updated. FFmpeg and Node.js stay at the installed build.
ENGINES = ("yt-dlp", "pytubefix")


def version():
    try:
        return (HERE / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def data_dir():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "makofetch"


def console_python():
    """The interpreter for child processes. pythonw.exe has no console to pipe from."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").is_file():
        return str(exe.parent / "python.exe")
    return str(exe)


# ---------------------------------------------------------------- engine updates

def parse_version(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or ""))


def dist_version(folder, name):
    """Version of an installed distribution inside folder, from its .dist-info name."""
    key = re.sub(r"[-_.]+", "_", name).lower()
    for info in Path(folder).glob("*.dist-info"):
        dist, _, ver = info.name[:-len(".dist-info")].rpartition("-")
        if re.sub(r"[-_.]+", "_", dist).lower() == key:
            return ver
    return None


def bundled_versions():
    import importlib.metadata as md
    found = {}
    for name in ENGINES:
        try:
            found[name] = md.version(name)
        except md.PackageNotFoundError:
            found[name] = None
    return found


def engine_root():
    return data_dir() / "engine"


def active_engine():
    """The updated engine folder, if it exists and is newer than the bundled yt-dlp.

    After the user installs a newer MakoFetch, an older update must not shadow it.
    """
    root = engine_root()
    try:
        name = (root / "active.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    folder = root / name
    if not name or "/" in name or "\\" in name or not folder.is_dir():
        return None
    updated = dist_version(folder, "yt-dlp")
    bundled = bundled_versions().get("yt-dlp")
    if not updated or parse_version(updated) <= parse_version(bundled):
        return None
    return folder


def use_engine(folder):
    if folder is None:
        return
    sys.path.insert(0, str(folder))
    old = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = str(folder) + (os.pathsep + old if old else "")


def requirement_specs():
    """The yt-dlp and PyTubeFix lines of the bundled requirements.txt, so updates stay
    within the version ranges this release was tested with (no upper bound on yt-dlp)."""
    specs = []
    try:
        lines = (HERE / "requirements.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        line = line.split("#", 1)[0].strip()
        name = re.split(r"[\[<>=!~ ;]", line, maxsplit=1)[0].lower()
        if name in ENGINES:
            specs.append(line)
    return specs or ["yt-dlp[default]", "pytubefix<12"]


def check_engine(folder):
    """Run the updated engine in a separate process before switching to it."""
    env = dict(os.environ, PYTHONPATH=str(folder))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    probe = ("import yt_dlp, pytubefix, nodejs_wheel, imageio_ffmpeg, yt_dlp.version as v; "
             "assert yt_dlp.YoutubeDL; print(v.__version__)")
    out = subprocess.run([console_python(), "-s", "-c", probe], env=env, capture_output=True,
                         text=True, timeout=120, creationflags=flags)
    if out.returncode:
        raise RuntimeError("the new engine failed to load:\n" + out.stderr[-2000:])
    cli = subprocess.run([console_python(), "-s", "-m", "yt_dlp", "--version"], env=env,
                         capture_output=True, text=True, timeout=120, creationflags=flags)
    if cli.returncode:
        raise RuntimeError("yt-dlp did not start:\n" + cli.stderr[-2000:])
    return out.stdout.strip()


def update_engine():
    root = engine_root()
    root.mkdir(parents=True, exist_ok=True)
    stage = root / ("engine-" + time.strftime("%Y%m%d-%H%M%S"))
    specs = requirement_specs()
    print("Installed MakoFetch " + version())
    print("Bundled engines: " + ", ".join(f"{k} {v}" for k, v in bundled_versions().items()))
    print("Downloading the newest " + " and ".join(specs) + " from PyPI...", flush=True)
    cmd = [console_python(), "-s", "-m", "pip", "install", "--disable-pip-version-check",
           "--no-cache-dir", "--no-input", "--only-binary=:all:", "--upgrade",
           "--target", str(stage), *specs]
    try:
        subprocess.run(cmd, check=True)
        # Keep using the installed FFmpeg and Node.js binaries; they are large and stable.
        for pattern in ("nodejs_wheel*", "imageio_ffmpeg*", "bin"):
            for extra in stage.glob(pattern):
                shutil.rmtree(extra, ignore_errors=True)
        new = check_engine(stage)
    except (subprocess.SubprocessError, RuntimeError, OSError) as exc:
        shutil.rmtree(stage, ignore_errors=True)
        print("\nUpdate failed, nothing was changed. MakoFetch keeps using its current engine.")
        print(str(exc)[-2000:])
        return 1
    bundled = bundled_versions().get("yt-dlp")
    if parse_version(new) <= parse_version(bundled):
        shutil.rmtree(stage, ignore_errors=True)
        reset_engine(quiet=True)
        print(f"\nThe installed yt-dlp {bundled} is already the newest. Nothing to update.")
        return 0
    pointer = root / "active.txt"
    temp = root / "active.tmp"
    temp.write_text(stage.name, encoding="utf-8")
    os.replace(temp, pointer)  # atomic switch
    for old in root.glob("engine-*"):
        if old != stage:
            shutil.rmtree(old, ignore_errors=True)
    print(f"\nUpdated yt-dlp {bundled} -> {new}. Restart MakoFetch to use it.")
    print("To undo, run the launcher with --reset-engine.")
    return 0


def reset_engine(quiet=False):
    shutil.rmtree(engine_root(), ignore_errors=True)
    if not quiet:
        print("MakoFetch now uses the engines that came with the installer.")
    return 0


# ---------------------------------------------------------------- single instance

def instance_file():
    return data_dir() / "instance.json"


def running_address():
    try:
        info = json.loads(instance_file().read_text(encoding="utf-8"))
        host = info["host"]
        ip, port = host.rsplit(":", 1)
        if ip != "127.0.0.1":
            return None
        conn = http.client.HTTPConnection(ip, int(port), timeout=2)
        conn.request("GET", "/", headers={"Host": host})
        response = conn.getresponse()
        body = response.read(4096)
        conn.close()
        if response.status == 200 and b"MakoFetch" in body:
            return "http://" + host + "/"
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        pass
    return None


# ---------------------------------------------------------------- Linux AppImage menu entry

def desktop_quote(path):
    """Quote an Exec argument: the spec's quoting rule, then its string escaping."""
    escaped = {"\\": "\\\\\\\\", '"': '\\\\"', "`": "\\\\`", "$": "\\\\$"}
    return '"' + "".join(escaped.get(c, c) for c in path) + '"'


def appimage_entries():
    share = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return (share / "applications" / "makofetch-appimage.desktop",
            share / "applications" / "makofetch-appimage-update.desktop",
            share / "icons" / "hicolor" / "256x256" / "apps" / "makofetch-appimage.png")


def appimage_desktop_entry():
    """Add MakoFetch to the application menu when run from an AppImage (no root needed)."""
    image = os.environ.get("APPIMAGE")
    appdir = os.environ.get("APPDIR")
    if not image or not appdir or sys.platform != "linux":
        return
    entry, update, icon = appimage_entries()
    exe = desktop_quote(image)
    common = "Type=Application\nIcon=makofetch-appimage\nCategories=AudioVideo;Video;Network;\n"
    texts = {
        entry: ("[Desktop Entry]\nName=MakoFetch\nComment=Save a public video as a single MP4\n"
                f"Exec={exe}\nTerminal=false\nStartupNotify=false\n" + common),
        update: ("[Desktop Entry]\nName=MakoFetch Engine Update\n"
                 "Comment=Update yt-dlp and PyTubeFix for MakoFetch\n"
                 f"Exec={exe} --update --pause\nTerminal=true\n" + common),
    }
    try:
        if icon.is_file() and all(p.is_file() and p.read_text(encoding="utf-8") == t
                                  for p, t in texts.items()):
            return
        icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(appdir) / "makofetch.png", icon)
        for path, text in texts.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    except OSError:
        pass


def remove_appimage_entry():
    for path in appimage_entries():
        path.unlink(missing_ok=True)
    print("Removed the MakoFetch menu entries.")
    return 0


# ---------------------------------------------------------------- app

def smoke_test():
    """Check that the bundled runtime, engines and FFmpeg work, without network access."""
    sys.path.insert(0, str(HERE))
    import engine
    import pytubefix
    import yt_dlp.version
    node, ffmpeg = engine.runtime()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for tool in ([ffmpeg, "-version"], [node, "--version"],
                 [console_python(), "-m", "yt_dlp", "--version"]):
        subprocess.run(tool, check=True, capture_output=True, timeout=120, creationflags=flags)
    print(json.dumps({"makofetch": version(), "python": sys.version.split()[0],
                      "yt-dlp": yt_dlp.version.__version__, "pytubefix": pytubefix.__version__,
                      "ffmpeg": ffmpeg, "node": node}))
    return 0


def serve(args):
    sys.path.insert(0, str(HERE))
    import app

    gui = not args.no_browser
    if gui and not args.port:
        address = running_address()
        if address:
            webbrowser.open(address)
            return 0

    app.engine.runtime()
    output = args.output.expanduser().resolve()
    with app.make_server(output, args.port) as server:
        address = "http://" + server.host + "/"
        print(f"MakoFetch {version()}  |  {address}\nSaving to {server.downloads.folder}", flush=True)
        state = instance_file()
        try:
            state.parent.mkdir(parents=True, exist_ok=True)
            state.write_text(json.dumps({"host": server.host, "pid": os.getpid()}), encoding="utf-8")
        except OSError:
            pass

        last = [time.monotonic()]
        handler = server.RequestHandlerClass

        class Seen(handler):
            def handle_one_request(self):
                last[0] = time.monotonic()
                super().handle_one_request()

        server.RequestHandlerClass = Seen

        def watch():
            # The page polls every few seconds; browsers slow timers in background tabs,
            # so wait several minutes and never stop while a download is active.
            while True:
                time.sleep(15)
                busy = any(j["state"] not in app.DONE for j in server.downloads.snapshot()["jobs"])
                if busy:
                    last[0] = time.monotonic()
                elif time.monotonic() - last[0] > args.idle_exit:
                    print("No open MakoFetch page for a while. Exiting.", flush=True)
                    server.shutdown()
                    return

        if gui and args.idle_exit > 0:
            threading.Thread(target=watch, daemon=True).start()
        if gui:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.downloads.close()
            try:
                if json.loads(state.read_text(encoding="utf-8")).get("pid") == os.getpid():
                    state.unlink()
            except (OSError, ValueError):
                pass
    return 0


def quiet_output():
    """pythonw.exe and desktop launchers have no console: keep a small log instead."""
    if sys.stdout is not None and sys.stdout.isatty():
        return
    try:
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "makofetch.log"
        if log.is_file() and log.stat().st_size > 1_000_000:
            log.replace(folder / "makofetch.old.log")
        stream = open(log, "a", encoding="utf-8", buffering=1)
    except OSError:
        stream = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = sys.stderr = stream


def main(argv=None):
    parser = argparse.ArgumentParser(prog="makofetch", description="MakoFetch local video downloader")
    parser.add_argument("--output", type=Path, default=Path.home() / "Downloads" / "MakoFetch",
                        help="folder for finished videos")
    parser.add_argument("--no-browser", action="store_true",
                        help="only run the local service (headless); stop with Ctrl+C")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--idle-exit", type=int, default=IDLE_SECONDS, metavar="SECONDS",
                        help="exit this long after the page was closed (0 = never)")
    parser.add_argument("--update", action="store_true",
                        help="update yt-dlp and PyTubeFix from PyPI, then exit")
    parser.add_argument("--reset-engine", action="store_true",
                        help="go back to the engines that came with the installer")
    parser.add_argument("--pause", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--remove-menu-entry", action="store_true",
                        help="AppImage only: remove the menu entry it added")
    parser.add_argument("--version", action="version", version="MakoFetch " + version())
    args = parser.parse_args(argv)

    sys.executable = console_python()
    if args.reset_engine:
        return reset_engine()
    if args.remove_menu_entry:
        return remove_appimage_entry()
    if args.update:
        code = update_engine()
        if args.pause:
            try:
                input("\nPress Enter to close this window.")
            except EOFError:
                pass
        return code
    use_engine(active_engine())
    if args.smoke_test:
        return smoke_test()
    if not args.no_browser or sys.stdout is None:
        quiet_output()
    if not args.no_browser:
        appimage_desktop_entry()
    return serve(args)


if __name__ == "__main__":
    raise SystemExit(main())
