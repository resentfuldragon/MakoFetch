"""Build a self-contained MakoFetch folder: a private Python runtime, every dependency
(yt-dlp, PyTubeFix, FFmpeg via imageio-ffmpeg, Node.js via nodejs-wheel-binaries) and
the app. The installers for each platform package this folder.

    python packaging/build_bundle.py --target linux-x86_64 --out build/bundle

The runtime is a relocatable CPython from python-build-standalone, pinned to one
release and checked against its published SHA-256 sums. Dependencies are the newest
versions allowed by requirements.txt at build time, so each release ships the
newest yt-dlp. Build machines need internet access; installed copies do not.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PBS_TAG = "20261215"
PYTHON_MINOR = "3.12"
TARGETS = {
    "windows-x64": "x86_64-pc-windows-msvc",
    "linux-x86_64": "x86_64-unknown-linux-gnu",
    "macos-arm64": "aarch64-apple-darwin",
}
APP_FILES = ["app.py", "engine.py", "youtube_worker.py", "requirements.txt", "VERSION",
             "LICENSE", "THIRD-PARTY-LICENSES.txt"]


def fetch(url, accept=None):
    headers = {"User-Agent": "makofetch-build"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + token
    if accept:
        headers["Accept"] = accept
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=300) as r:
        return r.read()


def download_runtime(triple, cache):
    release = json.loads(fetch(
        f"https://api.github.com/repos/astral-sh/python-build-standalone/releases/tags/{PBS_TAG}"))
    pattern = re.compile(rf"cpython-{re.escape(PYTHON_MINOR)}\.(\d+)\+{PBS_TAG}-{triple}-install_only\.tar\.gz")
    assets = {a["name"]: a["browser_download_url"] for a in release["assets"]}
    matches = sorted((int(m[1]), name) for name in assets if (m := pattern.fullmatch(name)))
    if not matches:
        raise SystemExit(f"No Python {PYTHON_MINOR} build for {triple} in release {PBS_TAG}")
    name = matches[-1][1]
    sums = fetch(assets["SHA256SUMS"]).decode()
    expected = next((line.split()[0] for line in sums.splitlines()
                     if line.strip().endswith(name)), None)
    if not expected:
        raise SystemExit("No checksum published for " + name)
    archive = cache / name
    if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        print("Downloading", name, flush=True)
        archive.write_bytes(fetch(assets[name]))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit(f"Checksum mismatch for {name}: {digest} != {expected}")
    print("Verified", name, digest, flush=True)
    return archive


def python_exe(runtime, windows):
    return runtime / ("python.exe" if windows else "bin/python3")


def trim(runtime, windows):
    """Drop parts of the standard library the app never uses (tests, IDLE, Tk)."""
    lib = runtime / "Lib" if windows else next((runtime / "lib").glob("python3.*"))
    for rel in ["test", "idlelib", "tkinter", "turtledemo", "turtle.py", "lib2to3", "ensurepip"]:
        target = lib / rel
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    patterns = (["tcl", "DLLs/_tkinter.pyd", "DLLs/tcl*.dll", "DLLs/tk*.dll", "include", "libs"]
                if windows else ["include", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*",
                                 "lib/libtcl*", "lib/libtk*", "share"])
    for pattern in patterns:
        for target in runtime.glob(pattern):
            shutil.rmtree(target) if target.is_dir() else target.unlink()
    for target in lib.glob("lib-dynload/_tkinter*"):
        target.unlink()
    for cache in runtime.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def licence_texts(site):
    """Full licence texts of every installed distribution, for the bundled notices file."""
    parts = []
    for info in sorted(site.glob("*.dist-info"), key=lambda p: p.name.lower()):
        meta = (info / "METADATA").read_text(encoding="utf-8", errors="replace")
        head = meta.split("\n\n", 1)[0]
        field = lambda key: next((l.split(":", 1)[1].strip() for l in head.splitlines()
                                  if l.startswith(key + ":")), "")
        lic = field("License-Expression") or field("License")
        if len(lic) > 120:
            lic = lic.splitlines()[0][:120]
        classifiers = [l.split("::")[-1].strip() for l in head.splitlines()
                       if l.startswith("Classifier: License ::")]
        files = sorted(p for p in info.rglob("*") if p.is_file() and re.search(
            r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", p.name, re.I))
        parts.append("=" * 78 + f"\n{field('Name')} {field('Version')}\n"
                     f"Licence: {lic or ', '.join(classifiers) or 'see below'}\n"
                     f"Home: {field('Home-page') or field('Project-URL')}\n" + "=" * 78)
        for f in files:
            parts.append(f"--- {f.relative_to(info)} ---\n" +
                         f.read_text(encoding="utf-8", errors="replace").strip())
    return "\n\n".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=ROOT / "build" / "cache")
    args = parser.parse_args()
    windows = args.target.startswith("windows")
    if sys.platform.startswith("win") != windows:
        raise SystemExit("Build each target on its own operating system (wheels must match).")

    out = args.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    args.cache.mkdir(parents=True, exist_ok=True)

    archive = download_runtime(TARGETS[args.target], args.cache)
    with tarfile.open(archive) as tar:
        tar.extractall(out, filter="tar") if hasattr(tarfile, "data_filter") else tar.extractall(out)
    (out / "python").rename(out / "runtime")
    runtime = out / "runtime"
    py = python_exe(runtime, windows)
    trim(runtime, windows)

    env = dict(os.environ, PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONNOUSERSITE="1")
    subprocess.run([str(py), "-m", "pip", "install", "--no-cache-dir", "--only-binary=:all:",
                    "--upgrade", "pip"], check=True, env=env)
    subprocess.run([str(py), "-m", "pip", "install", "--no-cache-dir", "--only-binary=:all:",
                    "-r", str(ROOT / "requirements.txt")], check=True, env=env)
    freeze = subprocess.run([str(py), "-m", "pip", "list", "--format=json"], check=True,
                            capture_output=True, text=True, env=env).stdout

    site = next(runtime.glob("Lib/site-packages" if windows else "lib/python3.*/site-packages"))
    # Only the node binary is used (by yt-dlp and PyTubeFix): drop headers, npm and corepack.
    for rel in ["include", "share", "lib/node_modules", "node_modules", "npm", "npx", "corepack",
                "npm.cmd", "npx.cmd", "corepack.cmd", "bin/npm", "bin/npx", "bin/corepack"]:
        target = site / "nodejs_wheel" / rel
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
    packages = {p["name"].lower(): p["version"] for p in json.loads(freeze)}

    app = out / "app"
    app.mkdir()
    for name in APP_FILES:
        shutil.copy2(ROOT / name, app / name)
    shutil.copytree(ROOT / "web", app / "web")
    shutil.copy2(ROOT / "packaging" / "launcher.py", app / "makofetch.py")
    icons = ROOT / "packaging" / "icons"
    for icon in ["makofetch.ico", "makofetch.icns", "makofetch-256.png", "makofetch.svg"]:
        shutil.copy2(icons / icon, out / icon)

    py_licence = next((p for p in [runtime / "LICENSE.txt", *runtime.glob("lib/python3.*/LICENSE.txt")]
                       if p.is_file()), None)
    notices = [(ROOT / "THIRD-PARTY-LICENSES.txt").read_text(encoding="utf-8"),
               "\n\nFULL LICENCE TEXTS OF THE BUNDLED PYTHON PACKAGES\n\n" + licence_texts(site)]
    node = packages["nodejs-wheel-binaries"]
    notices.append("\n\n" + "=" * 78 + f"\nNode.js {node} (nodejs_wheel/ folder): LICENSE file of Node.js and "
                   "the libraries built into it\n" + "=" * 78 + "\n" +
                   fetch(f"https://raw.githubusercontent.com/nodejs/node/v{node}/LICENSE").decode())
    ffmpeg = subprocess.run([str(py), "-c", "import imageio_ffmpeg, subprocess, sys; "
                             "sys.stdout.write(subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-version'], "
                             "capture_output=True, text=True).stdout)"],
                            check=True, capture_output=True, text=True, env=env).stdout
    notices.append("\n\n" + "=" * 78 + "\nFFmpeg (imageio_ffmpeg/binaries folder)\n" + "=" * 78 + "\n"
                   "This FFmpeg build is licensed under the GNU General Public License version 3\n"
                   "(it is configured with --enable-gpl --enable-version3 and includes x264/x265).\n"
                   "Source code: https://ffmpeg.org/download.html and the build recipe at\n"
                   "https://github.com/BtbN/FFmpeg-Builds (used by imageio-ffmpeg).\n"
                   "Build information reported by this binary:\n\n" + ffmpeg.strip() + "\n\n" +
                   (ROOT / "packaging" / "licenses" / "GPL-3.0.txt").read_text(encoding="utf-8"))
    if py_licence:
        notices.append("\n\n" + "=" * 78 + "\nCPython (runtime folder) and the libraries "
                       "built into it\n" + "=" * 78 + "\n" +
                       py_licence.read_text(encoding="utf-8", errors="replace"))
    (app / "THIRD-PARTY-LICENSES.txt").write_text("".join(notices), encoding="utf-8")

    manifest = {"version": (ROOT / "VERSION").read_text().strip(), "target": args.target,
                "python_build_standalone": PBS_TAG, "runtime_archive": archive.name,
                "packages": packages}
    (app / "bundle-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Precompile so read-only installs (/opt, Program Files) start quickly.
    subprocess.run([str(py), "-m", "compileall", "-q", "-j", "0", "--invalidation-mode",
                    "unchecked-hash", str(app), str(runtime)], check=False, env=env)
    print(json.dumps(manifest["packages"], indent=1))
    print("Bundle ready:", out)


if __name__ == "__main__":
    main()
