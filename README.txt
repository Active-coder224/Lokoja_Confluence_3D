LOKOJA CONFLUENCE 3D - height above the river, path-traced in forge3d
=====================================================================

Folders
  scripts\  the Python steps (run them in order) + config.py (all settings)
  data\     prepared data: clipped DEM, rivers, REM   (created by the scripts)
  output\   rendered images                           (created by the scripts)

ONE-TIME SETUP (Command Prompt)
  1. Install Python 3.12 from python.org (tick "Add python.exe to PATH").
  2. cd C:\GIS_Projects\Lokoja_Confluence_3D
     python -m venv .venv
     .venv\Scripts\activate
     pip install forge3d rasterio geopandas scipy pillow
  (Next time you only need:  cd ...  then  .venv\Scripts\activate)

RUN (from the scripts folder, with .venv active)
  cd scripts
  python 00_check_setup.py               checks packages + GPU
  python 01_prepare_data.py              clip + reproject DEM, extract rivers
      -> open data\lokoja_dem_utm32n.tif and data\lokoja_main_rivers.gpkg in QGIS
  python 02_make_rem.py                  build the height-above-river raster
      -> open data\lokoja_rem.tif in QGIS, style 0-20 m blue ramp, check it
  python 03_render_3d.py --preview       quick 640x360 test (a few minutes)
  python 04_add_title_legend.py --preview
      -> look at output\, change camera/sun in config.py, repeat
  python 03_render_3d.py                 full 1920x1080 render (slower)
  python 04_add_title_legend.py          final map with title + legend

TUNING (all in scripts\config.py)
  CAM_AZIMUTH_DEG / CAM_DISTANCE_M / CAM_HEIGHT_M   framing
  SUN_AZIMUTH_DEG / SUN_ELEVATION_DEG               shadows
  Z_EXAGGERATION                                    relief (3x like the reference)
  REM_MAX_M                                         where the blue ramp ends
  CREDITS                                           put your name in
  Colours: RAMP list in 03_render_3d.py

IF THE RENDER FAILS WITH "did not converge"
  That is forge3d refusing to give you a noisy image. Raise MAX_FRAMES
  or loosen VARIANCE_THRESHOLD (e.g. 2e-3) in config.py.
