"""
STEP 2 - Build the Relative Elevation Model (REM): height above the river.

A normal DEM says "this field is 52 m above sea level".
A REM says     "this field is 3 m above the river next to it".
That is what makes floodplains glow in the reference map.

How:
  1. Put a point every SAMPLE_EVERY_M metres along the river lines.
  2. At each point read the LOWEST DEM value within SEARCH_RADIUS_M.
     That approximates the water surface.
  3. Smooth those values along the river (running median) to remove spikes.
  4. Interpolate the points into a smooth "water surface" raster (IDW).
  5. REM = DEM - water surface.

Outputs (in data/): lokoja_river_points.gpkg, lokoja_water_surface.tif, lokoja_rem.tif
Run:  python 02_make_rem.py
Then: in QGIS, style lokoja_rem.tif with a 0-20 m blue ramp and check it.
"""
import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import rasterize
from scipy.ndimage import (minimum_filter, label, distance_transform_edt,
                           binary_closing)
from scipy.spatial import cKDTree
from shapely.ops import linemerge

from config import (DEM_UTM, RIVERS, RIVER_POINTS, WATER_SURFACE, REM, PIXEL_M,
                    WATER_MASK,
                    SAMPLE_EVERY_M, SEARCH_RADIUS_M, SMOOTH_SAMPLES,
                    IDW_NEIGHBOURS, IDW_POWER)

with rasterio.open(DEM_UTM) as src:
    dem = src.read(1)
    profile = src.profile
    transform = src.transform
    crs = src.crs
H, W = dem.shape

# Lowest value within the search radius, for every pixel (done once)
r = max(1, int(round(SEARCH_RADIUS_M / PIXEL_M)))
yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
disk = (xx ** 2 + yy ** 2) <= r ** 2
dem_filled = np.where(np.isfinite(dem), dem, np.nanmax(dem))
local_min = minimum_filter(dem_filled, footprint=disk, mode="nearest")


def running_median(values, window):
    half = window // 2
    padded = np.pad(values, half, mode="edge")
    return np.array([np.median(padded[i:i + window]) for i in range(len(values))])


# ----------------------------------------------------- 1-3 sample the river
rivers = gpd.read_file(RIVERS)
merged = linemerge(list(rivers.geometry.explode(index_parts=False)))
lines = list(merged.geoms) if hasattr(merged, "geoms") else [merged]

xs, ys, zs = [], [], []
inv = ~transform
for line in lines:
    n = max(2, int(line.length // SAMPLE_EVERY_M))
    pts = [line.interpolate(d) for d in np.linspace(0, line.length, n)]
    px = np.array([p.x for p in pts])
    py = np.array([p.y for p in pts])
    cols, rows = inv * (px, py)
    cols = np.clip(cols.astype(int), 0, W - 1)
    rows = np.clip(rows.astype(int), 0, H - 1)
    z = local_min[rows, cols]
    z = running_median(z, SMOOTH_SAMPLES)
    xs.append(px); ys.append(py); zs.append(z)

xs, ys, zs = map(np.concatenate, (xs, ys, zs))

# Throw away bad samples: SRTM has a few holes/pits near the water that read
# far too low (e.g. 7 m where the river is ~34 m). The river only drops a few
# metres across the map, so anything more than 6 m below the typical level is
# an error.
typical = np.median(zs)
keep = zs > typical - 6
print(f"{len(zs)} river samples; dropped {np.sum(~keep)} bad ones")
xs, ys, zs = xs[keep], ys[keep], zs[keep]
print(f"water level {zs.min():.1f}-{zs.max():.1f} m")
gpd.GeoDataFrame({"water_m": zs}, geometry=gpd.points_from_xy(xs, ys),
                 crs=crs).to_file(RIVER_POINTS, driver="GPKG")

# ----------------------------------------------------- 4 IDW water surface
tree = cKDTree(np.column_stack([xs, ys]))
cols, rows = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
gx, gy = transform * (cols.ravel(), rows.ravel())
dist, idx = tree.query(np.column_stack([gx, gy]), k=IDW_NEIGHBOURS, workers=-1)
dist = np.maximum(dist, 1.0)
w = 1.0 / dist ** IDW_POWER
surface = (np.sum(w * zs[idx], axis=1) / np.sum(w, axis=1)).reshape(H, W)
surface = surface.astype("float32")

# ----------------------------------------------------- 5 REM
rem = (dem - surface).astype("float32")

# Open water fix. SRTM flattened every lake and river into level "steps"
# (e.g. 34 m, then 35 m, then 36 m downstream). Against a smooth water
# surface those steps read as water 1-5 m ABOVE the river, which shows up as
# blocky patches. SRTM water is perfectly flat, so: find large, perfectly
# flat areas near the rivers and set them to 0 m above the river.
gy, gx = np.gradient(dem_filled)
flat = (np.hypot(gx, gy) < 1e-3) & (rem < 12)
labels, n_lab = label(flat)
sizes = np.bincount(labels.ravel())
river_px = rasterize([(g, 1) for g in rivers.geometry], out_shape=(H, W),
                     transform=transform, all_touched=True).astype(bool)
near_river = distance_transform_edt(~river_px) * PIXEL_M < 2500
keep = np.zeros(n_lab + 1, bool)
keep[1:] = sizes[1:] >= 200                       # ignore tiny flat specks
touch = np.unique(labels[near_river & flat])
keep_touch = np.zeros(n_lab + 1, bool); keep_touch[touch] = True
water = keep[labels] & keep_touch[labels] & (labels > 0)
water = binary_closing(water, iterations=2) & (rem < 12)
rem[water] = 0.0
print(f"open water: {water.sum() * PIXEL_M**2 / 1e6:.1f} km2 set to river level")

rem = np.where(np.isfinite(dem), np.maximum(rem, 0.0), np.nan).astype("float32")
wprof = dict(profile); wprof.update(dtype="uint8", nodata=0)
with rasterio.open(WATER_MASK, "w", **wprof) as dst:
    dst.write(water.astype("uint8"), 1)

profile.update(dtype="float32", nodata=np.nan, compress="deflate")
for path, arr in ((WATER_SURFACE, surface), (REM, rem)):
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)
share = np.nanmean(rem < 5) * 100
print(f"REM saved: {REM}")
print(f"  {share:.1f}% of the area is less than 5 m above the river")
