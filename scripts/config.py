"""
config.py - every setting for the Lokoja confluence 3D map lives here.

Change values in this file, not in the other scripts. Each script does
`from config import *`, so one edit here updates the whole pipeline.
"""
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. FOLDERS
# ---------------------------------------------------------------------------
# PROJECT is the folder that holds scripts/, data/ and output/.
PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"        # raw + prepared data
OUTPUT = PROJECT / "output"    # rendered images
DATA.mkdir(exist_ok=True)
OUTPUT.mkdir(exist_ok=True)

# Your existing Nigeria-wide inputs (already on your computer)
SOURCE_DEM = Path(r"C:\GIS_Projects\Nigeria_elevation\Nigeria_SRTM_30m.tif")
SOURCE_RIVERS = Path(r"C:\GIS_Projects\Nigeria_elevation\Nigeria_Rivers.shp")

# Files the pipeline creates
DEM_UTM = DATA / "lokoja_dem_utm32n.tif"        # step 1
RIVERS = DATA / "lokoja_main_rivers.gpkg"       # step 1
RIVER_POINTS = DATA / "lokoja_river_points.gpkg"  # step 2 (for checking in QGIS)
WATER_SURFACE = DATA / "lokoja_water_surface.tif"  # step 2
REM = DATA / "lokoja_rem.tif"                   # step 2  <- the key layer
WATER_MASK = DATA / "lokoja_water_mask.tif"     # step 2  open water (SRTM flat surface)
ALBEDO = DATA / "lokoja_albedo.npy"             # step 3 (colours draped on terrain)

RENDER_RAW = OUTPUT / "lokoja_render_raw.png"   # step 3
RENDER_PREVIEW = OUTPUT / "lokoja_render_preview.png"
RENDER_DEPTH = DATA / "lokoja_render_depth.npy"     # step 3: distance to terrain per pixel
RENDER_CAMERA = DATA / "lokoja_render_camera.json"  # step 3: camera used (for the animation)
ANIMATION = OUTPUT / "Lokoja_Confluence_flow.mp4"   # step 5
FINAL_MAP = OUTPUT / "Lokoja_Confluence_REM_3D.png"  # step 4

# ---------------------------------------------------------------------------
# 2. STUDY AREA  (lon/lat, WGS84)
# ---------------------------------------------------------------------------
# Niger-Benue confluence at Lokoja, Kogi State, with Mount Patti on the west
# bank. To map a different river, change these four numbers and UTM_EPSG.
WEST, SOUTH, EAST, NORTH = 6.55, 7.62, 6.95, 7.98
UTM_EPSG = 32632          # WGS84 / UTM zone 32N (Lokoja is at ~6.7 E)
PIXEL_M = 30              # output DEM resolution in metres

# Rivers in Nigeria_Rivers.shp (HydroRIVERS) carry average discharge in
# DIS_AV_CMS. The Niger here is ~5,800 m3/s and the Benue ~2,900 m3/s,
# so 1000 keeps only those two big channels.
MIN_DISCHARGE = 1000

# ---------------------------------------------------------------------------
# 3. RELATIVE ELEVATION MODEL (REM) SETTINGS
# ---------------------------------------------------------------------------
SAMPLE_EVERY_M = 120      # one water-level sample every 120 m along the river
SEARCH_RADIUS_M = 300     # take the LOWEST DEM cell within this radius
                          # (HydroRIVERS lines can sit a few hundred m off the
                          # real channel; the minimum finds the water surface)
SMOOTH_SAMPLES = 15       # running-median window along the river (removes spikes)
IDW_NEIGHBOURS = 16       # samples used for each pixel when interpolating
IDW_POWER = 2.0
REM_MAX_M = 20            # colour ramp ends here (Brian used 20 m / 66 ft)

# ---------------------------------------------------------------------------
# 4. 3D RENDER SETTINGS
# ---------------------------------------------------------------------------
Z_EXAGGERATION = 3.0      # "3x vertical", like the reference map
DEM_SMOOTH_SIGMA = 1.2    # blur (in pixels) to calm SRTM noise; 0 = off
RENDER_W, RENDER_H = 3840, 2160   # final size (4K: sharp still + room for the animation push-in)
PREVIEW_W, PREVIEW_H = 640, 360   # quick test size
TILE_MAX_PIXELS = 600_000  # biggest tile (keeps GPU memory under 512 MB)

# Camera. The target is the point the camera looks at (lon, lat).
CAM_TARGET = (6.752, 7.785)   # just north of where the Benue meets the Niger
CAM_AZIMUTH_DEG = 135     # direction FROM the target TO the camera
                          # (0 = camera north of target, 90 = east, 180 = south)
CAM_DISTANCE_M = 22000    # horizontal distance from target to camera
CAM_HEIGHT_M = 11000       # camera height above the target
CAM_FOV_DEG = 38          # vertical field of view

# Sun
SUN_AZIMUTH_DEG = 240     # sun from the upper-left of the view (camera looks north-west)
SUN_ELEVATION_DEG = 30    # low sun = long, dramatic shadows
SUN_INTENSITY = 2.6
ENV_INTENSITY = 0.45      # soft sky light that fills the shadows

# Path-tracing convergence. forge3d keeps adding frames until the noise
# (variance) is below VARIANCE_THRESHOLD; if it reaches MAX_FRAMES first it
# raises an error instead of handing you a noisy image.
MIN_FRAMES = 32
MIN_FRAMES_FULL = 320     # full render: every tile gets at least this many frames,
                          # so neighbouring tiles match and no seams show
MAX_FRAMES = 1024
VARIANCE_THRESHOLD = 1e-3
SAMPLES_PER_FRAME = 2

# ---------------------------------------------------------------------------
# 5. MAP TEXT
# ---------------------------------------------------------------------------
TITLE = "NIGER & BENUE CONFLUENCE"
SUBTITLE = "Height above the rivers at Lokoja, Kogi State, Nigeria"
AUTHOR = "Adeola Adesanmi"
CREDITS = f"SRTM 30 m DEM  \u00b7  HydroRIVERS  \u00b7  3x vertical  \u00b7  path-traced in forge3d  \u00b7  {AUTHOR}"
LEGEND_TITLE = "ABOVE THE WATER SURFACE"
