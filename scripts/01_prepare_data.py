"""
STEP 1 - Prepare the data.

  a) Cut the study area out of the Nigeria-wide SRTM DEM and reproject it
     from degrees (EPSG:4326) to metres (UTM zone 32N), 30 m pixels.
     A 3D renderer needs metres so that height and distance use the same unit.
  b) Pull the Niger and Benue main channels out of Nigeria_Rivers.shp.

Outputs (in data/):  lokoja_dem_utm32n.tif, lokoja_main_rivers.gpkg
Run:  python 01_prepare_data.py
Then: open both in QGIS and check they line up.
"""
import numpy as np
import geopandas as gpd
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds, Resampling
from rasterio.windows import from_bounds
from shapely.geometry import box

from config import (SOURCE_DEM, SOURCE_RIVERS, DEM_UTM, RIVERS, WEST, SOUTH,
                    EAST, NORTH, UTM_EPSG, PIXEL_M, MIN_DISCHARGE)

# ---------------------------------------------------------------- a) DEM
pad = 0.02  # read a little extra so reprojection has no empty edges
with rasterio.open(SOURCE_DEM) as src:
    print("Source DEM CRS:", src.crs, " size:", src.width, "x", src.height)
    # The study box is in lon/lat; convert it to the DEM's own CRS
    # (your Nigeria_SRTM_30m.tif is already in UTM 32N metres).
    sb = transform_bounds("EPSG:4326", src.crs, WEST - pad, SOUTH - pad,
                          EAST + pad, NORTH + pad)
    win = from_bounds(*sb, src.transform)
    win = win.round_offsets().round_lengths()
    dem = src.read(1, window=win).astype("float32")
    src_transform = src.window_transform(win)
    src_crs = src.crs
    nodata = src.nodata

if nodata is not None:
    dem[dem == nodata] = np.nan

# Target grid: the study box in UTM metres, PIXEL_M metres per pixel
dst_crs = f"EPSG:{UTM_EPSG}"
left, bottom, right, top = transform_bounds("EPSG:4326", dst_crs,
                                            WEST, SOUTH, EAST, NORTH)
width = int((right - left) // PIXEL_M)
height = int((top - bottom) // PIXEL_M)
transform = from_origin(left, top, PIXEL_M, PIXEL_M)
out = np.full((height, width), np.nan, dtype="float32")
reproject(dem, out, src_transform=src_transform, src_crs=src_crs,
          src_nodata=np.nan, dst_transform=transform, dst_crs=dst_crs,
          dst_nodata=np.nan, resampling=Resampling.bilinear)

profile = dict(driver="GTiff", width=width, height=height, count=1,
               dtype="float32", crs=dst_crs, transform=transform,
               nodata=np.nan, compress="deflate")
with rasterio.open(DEM_UTM, "w", **profile) as dst:
    dst.write(out, 1)
print(f"DEM saved: {DEM_UTM}  ({width} x {height} px, "
      f"{np.nanmin(out):.0f}-{np.nanmax(out):.0f} m)")

# ---------------------------------------------------------------- b) rivers
rivers = gpd.read_file(SOURCE_RIVERS, bbox=(WEST, SOUTH, EAST, NORTH))
rivers = rivers[rivers["DIS_AV_CMS"] >= MIN_DISCHARGE]
rivers = rivers.clip(box(WEST, SOUTH, EAST, NORTH)).to_crs(dst_crs)
rivers = rivers[["DIS_AV_CMS", "RIV_ORD", "geometry"]]
rivers.to_file(RIVERS, driver="GPKG")
print(f"Rivers saved: {RIVERS}  ({len(rivers)} segments)")
