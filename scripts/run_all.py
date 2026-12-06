"""
run_all.py - one-click runner for VS Code.

Open this file in VS Code and press the Run (triangle) button, top right.
It will:
  1. create a private Python environment in  ..\\.venv  (first time only)
  2. install forge3d, rasterio, geopandas, scipy, pillow into it
  3. run the steps one after another with that environment

Change STEPS below to choose which steps run. After you are happy with the
preview, switch to the FULL list to make the 1920x1080 map.
"""
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PROJECT = SCRIPTS.parent
VENV = PROJECT / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
PACKAGES = ["forge3d", "rasterio", "geopandas", "scipy", "pillow", "imageio-ffmpeg"]

PREVIEW = [
    ["00_check_setup.py"],
    ["01_prepare_data.py"],
    ["02_make_rem.py"],
    ["03_render_3d.py", "--preview"],
    ["04_add_title_legend.py", "--preview"],
]
FULL = [
    ["02_make_rem.py"],
    ["03_render_3d.py"],
    ["04_add_title_legend.py"],
]
ANIMATE = [
    ["05_make_animation.py"],
]
STEPS = ANIMATE             # PREVIEW = quick test, FULL = 4K render + map, ANIMATE = MP4


def run(cmd):
    print("\n" + "=" * 70 + "\n> " + " ".join(str(c) for c in cmd) + "\n" + "=" * 70, flush=True)
    result = subprocess.run(cmd, cwd=SCRIPTS)
    if result.returncode != 0:
        print(f"\nSTOPPED: that step failed (exit code {result.returncode}). "
              "Copy the error above and send it to Claude.")
        sys.exit(result.returncode)


print("Python running this launcher:", sys.executable, sys.version.split()[0])

if not VENV_PY.exists():
    print("Creating the project environment (.venv) - first time only...")
    run([sys.executable, "-m", "venv", str(VENV)])
    run([str(VENV_PY), "-m", "pip", "install", "--upgrade", "pip"])
    run([str(VENV_PY), "-m", "pip", "install", *PACKAGES])
else:
    print("Environment already exists:", VENV)
    # make sure packages added later (e.g. imageio-ffmpeg for step 5) are there
    run([str(VENV_PY), "-m", "pip", "install", "--quiet", *PACKAGES])

for step in STEPS:
    run([str(VENV_PY), *step])

print("\nDONE. Look in:", PROJECT / "output")
