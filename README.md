# Niger & Benue Confluence — 3D height-above-river map and flow animation

A path-traced 3D map of the **Niger–Benue confluence at Lokoja, Kogi State, Nigeria**, coloured by
**height above the river** (a Relative Elevation Model, REM), with an animation of both rivers
flowing downstream.

![Niger & Benue Confluence](output/Lokoja_Confluence_REM_3D.png)

🎬 Animation: [`output/Lokoja_Confluence_flow.mp4`](output/Lokoja_Confluence_flow.mp4)

By **Adeola Adesanmi**. Inspired by Brian Busch's Little Snake River map made with
[forge3d](https://github.com/milos-agathon/forge3d) by Milos Popovic.

---

## What the map shows

A normal elevation map says *"this field is 52 m above sea level"*.
A REM says *"this field is 3 m above the river next to it"*.

Dark navy is open water. Blues are land within a few metres of the water surface: the
floodplains that go under water first when the rivers rise (Lokoja flooded badly in 2012 and
2022). Pale beige is 20 m or more above the river. Relief is exaggerated 3×.

## Data

| Data | Source |
|---|---|
| Elevation | SRTM 30 m DEM (reprojected to WGS 84 / UTM 32N) |
| River centrelines + discharge | HydroRIVERS (Niger ≈ 5,800 m³/s, Benue ≈ 2,900 m³/s at Lokoja) |

The raw data is not included in this repository (it is too large). Point `SOURCE_DEM` and
`SOURCE_RIVERS` in `scripts/config.py` to your own copies.

## Method

| Step | Script | What it does |
|---|---|---|
| 0 | `00_check_setup.py` | Checks packages and that forge3d can see the GPU |
| 1 | `01_prepare_data.py` | Clips the DEM to the study area at 30 m in UTM 32N; extracts the Niger and Benue main stems (discharge ≥ 1,000 m³/s) |
| 2 | `02_make_rem.py` | Samples the water level every 120 m along the rivers (lowest DEM cell within 300 m), drops outliers, smooths along the channel, interpolates a water surface (IDW) and subtracts it from the DEM. **Fixes SRTM's flattened, stepped water bodies** by detecting perfectly flat surfaces near the rivers and setting them to 0 m above the river |
| 3 | `03_render_3d.py` | Drapes the REM colours on the terrain and **path-traces** it on the GPU with forge3d until every tile converges (4K, rendered in 16 tiles to stay under the 512 MB memory limit). Saves per-pixel depth and the camera for step 5 |
| 4 | `04_add_title_legend.py` | Title, legend and credits (Pillow) |
| 5 | `05_make_animation.py` | Rebuilds each pixel's real-world position from depth + camera, releases ~6,000 tracers on the open water and moves them **downstream** (direction from HydroRIVERS, fastest mid-channel, slower at the banks), hides tracers behind hills with a depth test, adds a slow push-in, labels and titles, and writes an H.264 MP4 |

`run_all.py` is a one-click runner for VS Code: it creates a virtual environment, installs the
packages and runs the steps you choose (`PREVIEW`, `FULL` or `ANIMATE`).

> The animation shows the real **direction** of flow; the **speed** is a stylised time-lapse,
> not measured velocity.

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on macOS/Linux)
pip install forge3d rasterio geopandas scipy pillow imageio-ffmpeg
cd scripts
python run_all.py                 # or run the numbered scripts in order
```

Every setting (study area, camera, sun, exaggeration, colours, text) is in `scripts/config.py`.
To map another river, change the bounding box, `UTM_EPSG`, camera target and title.

Tested on Windows 11, Python 3.14, Intel UHD integrated graphics (Vulkan).
A 4K render takes about 18 minutes; the 16-second animation about 25 minutes.

## Tools

- [forge3d](https://github.com/milos-agathon/forge3d) — GPU path-traced terrain rendering
- rasterio, GeoPandas, SciPy, NumPy, Pillow, FFmpeg
- QGIS, for checking the intermediate layers
- VS Code
- Built with help from Claude (Anthropic)

## Licence

Code: MIT (see `LICENSE`). Map and animation: © Adeola Adesanmi. Please credit if you share them.
