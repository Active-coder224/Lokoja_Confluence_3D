"""
STEP 3 - Path-trace the 3D scene with forge3d.

  1. Colour the terrain: the REM decides the colour of every DEM pixel
     (dark navy in the river -> blues on the floodplain -> pale beige above
     20 m). This colour grid is the "albedo map" draped on the terrain.
  2. Place the camera and the sun.
  3. forge3d traces light rays on your GPU, frame after frame, until the
     image stops changing (it has converged). If it never converges within
     MAX_FRAMES it raises an error rather than saving a noisy picture.
  4. Replace the empty sky with a dark gradient and add a little distance haze.

Run a fast low-resolution test first:   python 03_render_3d.py --preview
When the framing looks right, run full:  python 03_render_3d.py
Output: output/lokoja_render_preview.png or output/lokoja_render_raw.png
"""
import sys
import time
import math

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import transform as warp_transform

import forge3d as f3d
from config import *  # noqa: F401,F403  (all settings)

PREVIEW = "--preview" in sys.argv
OUT_W, OUT_H = (PREVIEW_W, PREVIEW_H) if PREVIEW else (RENDER_W, RENDER_H)
OUT_PATH = RENDER_PREVIEW if PREVIEW else RENDER_RAW

# ------------------------------------------------------------ load rasters
with rasterio.open(DEM_UTM) as src:
    dem = src.read(1)
    T = src.transform
    crs = src.crs
with rasterio.open(REM) as src:
    rem = src.read(1)

dem = np.where(np.isfinite(dem), dem, np.nanmin(dem)).astype(np.float32)
# SRTM is grainy (radar noise, trees). A light blur makes the hills read as
# smooth landforms, closer to the lidar look of the reference map.
if DEM_SMOOTH_SIGMA > 0:
    from scipy.ndimage import gaussian_filter
    dem = gaussian_filter(dem, DEM_SMOOTH_SIGMA).astype(np.float32)
rem = np.where(np.isfinite(rem), rem, REM_MAX_M).astype(np.float32)
H, W = dem.shape
base = float(dem.min())
height = (dem - base).astype(np.float32)   # heights relative to the lowest point

# ------------------------------------------------------------ 1. colours


def hex_to_linear(h):
    """sRGB hex colour -> linear RGB (what the path tracer expects)."""
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


# (metres above river, colour). Edit these to restyle the map.
RAMP = [
    (0.0, "#0a2340"),   # river: deep navy
    (1.0, "#123f66"),
    (3.0, "#2f6f9c"),   # 3 m (10 ft) mark on the legend
    (7.0, "#7ea6bd"),
    (12.0, "#c2cfcf"),
    (REM_MAX_M, "#d8d2bf"),  # 20 m: pale beige, blends into the land
]
LAND = hex_to_linear("#cfcac2")  # terrain colour above the ramp

stops = np.array([s for s, _ in RAMP], dtype=np.float32)
cols = np.stack([hex_to_linear(c) for _, c in RAMP])
albedo = np.empty((H, W, 4), dtype=np.float32)
for ch in range(3):
    albedo[..., ch] = np.interp(rem, stops, cols[:, ch])
# fade the ramp into plain land colour between 20 and 30 m
fade = np.clip((rem - REM_MAX_M) / 10.0, 0, 1)[..., None]
albedo[..., :3] = albedo[..., :3] * (1 - fade) + LAND * fade
albedo[..., 3] = 1.0
np.save(ALBEDO, albedo)

# ------------------------------------------------------------ 2. camera
# forge3d world: x = metres east of the DEM centre, z = metres SOUTH of the
# centre, y = height (x exaggeration). Row 0 of the DEM is the north edge.
cx_utm, cy_utm = T * (W / 2, H / 2)
(tx,), (ty,) = warp_transform("EPSG:4326", crs, [CAM_TARGET[0]], [CAM_TARGET[1]])
col, row = ~T * (tx, ty)
target_h = float(height[int(np.clip(row, 0, H - 1)), int(np.clip(col, 0, W - 1))])
target = (tx - cx_utm, target_h * Z_EXAGGERATION, cy_utm - ty)

az = math.radians(CAM_AZIMUTH_DEG)
origin = (target[0] + CAM_DISTANCE_M * math.sin(az),
          target[1] + CAM_HEIGHT_M,
          target[2] - CAM_DISTANCE_M * math.cos(az))   # north = -z
camera = {"origin": origin, "look_at": target, "up": (0.0, 1.0, 0.0),
          "fov_y": float(CAM_FOV_DEG)}

# ------------------------------------------------------------ 3. path trace
print(f"Rendering {OUT_W} x {OUT_H}  (GPU: {f3d.has_gpu()}) ...")
t0 = time.time()


def progress(evt):
    if evt.completed_frames % 32 == 0:
        var = "?" if evt.variance is None else f"{evt.variance:.5f}"
        print(f"  frame {evt.completed_frames:4d}  noise {var}  "
              f"(target {VARIANCE_THRESHOLD})  {evt.elapsed_seconds:.0f} s")


# forge3d caps one render at 512 MB of GPU-visible memory, so a big image is
# rendered as tiles (pieces of one virtual camera sensor) and stitched.
# Split into 1, 2x2 or 4x4 equal tiles: halves and quarters are exact
# fractions, which forge3d's tile check needs (640 px tiles failed at 4K).
rgba = np.zeros((OUT_H, OUT_W, 4), dtype=np.uint8)
depth = np.full((OUT_H, OUT_W), np.nan, dtype=np.float32)
n = next(k for k in (1, 2, 4, 8) if (OUT_W / k) * (OUT_H / k) <= TILE_MAX_PIXELS)
tw, th = OUT_W // n, OUT_H // n
tiles = [(ix, iy) for iy in range(n) for ix in range(n)]
for i, (ix, iy) in enumerate(tiles, 1):
    x0, y0 = ix * tw, iy * th
    print(f" tile {i}/{len(tiles)}  ({x0},{y0}  {tw}x{th})")
    result = f3d.hybrid_render_terrain_reference(
        height, tw, th, camera,
        spacing=(abs(T.a), abs(T.e)),
        exaggeration=Z_EXAGGERATION,
        albedo_map=albedo, albedo_sampling="bilinear",
        camera_model="pinhole",
        sensor_rect=(ix / n, iy / n, (ix + 1) / n, (iy + 1) / n),
        full_width=OUT_W, full_height=OUT_H, pixel_offset=(x0, y0),
        sun_azimuth_deg=SUN_AZIMUTH_DEG, sun_elevation_deg=SUN_ELEVATION_DEG,
        sun_intensity=SUN_INTENSITY, env_intensity=ENV_INTENSITY,
        spp=SAMPLES_PER_FRAME,
        min_frames=MIN_FRAMES if PREVIEW else MIN_FRAMES_FULL,
        max_frames=MAX_FRAMES,
        variance_threshold=VARIANCE_THRESHOLD,
        earth_model="flat", refraction_model="none",
        on_progress=progress,
    )
    if not result["converged"]:
        raise RuntimeError("tile did not converge: raise MAX_FRAMES in config.py")
    rgba[y0:y0 + th, x0:x0 + tw] = result["rgba"]
    depth[y0:y0 + th, x0:x0 + tw] = result["depth"]
    print(f"   converged after {result['frames']} frames")
print(f"  finished in {time.time() - t0:.0f} s")

# Save what the animation step needs: per-pixel distance to the terrain and
# the exact camera, so flowing water can be placed in the picture correctly.
if not PREVIEW:
    import json
    np.save(RENDER_DEPTH, depth)
    RENDER_CAMERA.write_text(json.dumps({
        "origin": origin, "look_at": target, "fov_y": CAM_FOV_DEG,
        "width": OUT_W, "height": OUT_H, "centre_utm": [cx_utm, cy_utm],
        "base_height": base, "exaggeration": Z_EXAGGERATION}, indent=2))

# ------------------------------------------------------------ 4. sky + haze
rgb = rgba[..., :3].astype(np.float32) / 255
sky = ~np.isfinite(depth)

# distance haze: far terrain fades slightly towards a cool grey-blue
haze_col = np.array([0.62, 0.66, 0.70], dtype=np.float32)
d = np.where(sky, 0, depth)
dmax = np.nanpercentile(depth[~sky], 99) if (~sky).any() else 1
haze = np.clip((d / dmax - 0.35) / 0.65, 0, 1)[..., None] * 0.35
rgb = rgb * (1 - haze) + haze_col * haze

# sky: dark navy at the top to a lighter slate at the horizon
t = np.linspace(0, 1, OUT_H, dtype=np.float32)[:, None, None]
top = np.array([0.07, 0.09, 0.13], dtype=np.float32)
horizon = np.array([0.24, 0.30, 0.38], dtype=np.float32)
sky_rgb = top * (1 - t ** 0.8) + horizon * t ** 0.8
rgb = np.where(sky[..., None], np.broadcast_to(sky_rgb, rgb.shape), rgb)

Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).save(OUT_PATH)
print("Saved:", OUT_PATH)
