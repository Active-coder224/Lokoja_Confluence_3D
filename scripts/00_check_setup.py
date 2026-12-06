"""
STEP 0 - Check that Python, the GIS libraries and forge3d all work,
and that forge3d can see your graphics card (GPU).

Run:  python 00_check_setup.py
"""
import importlib

print("Checking Python packages...")
for name in ["numpy", "rasterio", "geopandas", "scipy", "PIL", "forge3d"]:
    try:
        mod = importlib.import_module(name)
        print(f"  OK   {name:10s} {getattr(mod, '__version__', '')}")
    except Exception as exc:  # noqa: BLE001
        print(f"  MISSING {name}: {exc}")

import forge3d as f3d

print("\nforge3d version:", f3d.__version__)
print("GPU available  :", f3d.has_gpu())
try:
    for adapter in f3d.enumerate_adapters():
        print("  adapter:", adapter)
except Exception as exc:  # noqa: BLE001
    print("  (could not list adapters:", exc, ")")

from config import SOURCE_DEM, SOURCE_RIVERS, PROJECT

print("\nProject folder :", PROJECT)
for p in (SOURCE_DEM, SOURCE_RIVERS):
    print(("  found   " if p.exists() else "  MISSING ") + str(p))

if f3d.has_gpu():
    print("\nAll good - go to step 1.")
else:
    print("\nforge3d cannot see a GPU. Update your graphics driver and try again.")
