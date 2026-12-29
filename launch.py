"""Set up a private environment on first run. No administrator access required."""
import os
import subprocess
import sys
from pathlib import Path

if sys.version_info < (3, 10):
    raise SystemExit("MakoFetch needs Python 3.10 or newer. Install Python 3.12 and try again.")

root = Path(__file__).resolve().parent
env = root / ".venv"
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
stamp = env / ".requirements"
requirements = (root / "requirements.txt").read_bytes()
args = sys.argv[1:]
update = "--update" in args
if update:
    args.remove("--update")
# No stamp means setup never finished. Rebuilding also repairs an environment left without pip.
if not python.exists() or not stamp.exists():
    print("Creating the MakoFetch environment...", flush=True)
    subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
if update or not stamp.exists() or stamp.read_bytes() != requirements:
    print("Installing the video tools. The first launch may take a few minutes.", flush=True)
    subprocess.run([str(python), "-m", "pip", "install", "--upgrade", "-r",
                    str(root / "requirements.txt")], check=True)
    stamp.write_bytes(requirements)
try:
    raise SystemExit(subprocess.call([str(python), str(root / "app.py"), *args]))
except KeyboardInterrupt:
    pass
