"""
STEP 5 - Animate the rivers flowing (MP4 for LinkedIn / X).

The 3D scene is path-traced ONCE (step 3, full 4K render). This step then:
  1. Rebuilds the real-world position of every pixel from the render's depth
     and camera, so we know exactly where the water is in the picture.
  2. Releases thousands of "tracer" particles on the open water (step 2 mask)
     and moves them DOWNSTREAM. The direction comes from the HydroRIVERS lines
     (they are digitised in the flow direction); the speed is fastest in
     mid-channel and slows near the banks, like a real river.
  3. Projects the particles into the camera view, hides any that would be
     behind a hill (depth test), and lets them leave fading trails.
  4. Adds a slow camera push-in, cartographic labels, the title block, the
     legend and credits, then writes an H.264 MP4.

Run (after the full step 3 render):  python 05_make_animation.py
Quick low-res test:                  python 05_make_animation.py --test
Output: output/Lokoja_Confluence_flow.mp4
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import geopandas as gpd
import rasterio
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
from shapely.ops import linemerge

from config import *  # noqa: F401,F403

TEST = "--test" in sys.argv

# ------------------------------------------------------------- settings
FPS = 30
SECONDS = 16
OUT_W, OUT_H = (960, 540) if TEST else (1920, 1080)
N_PARTICLES = 6000           # tracers on the water
SPEED_M_PER_FRAME = 55       # time-lapse speed in mid-channel (metres/frame)
LIFE_FRAMES = (60, 160)      # each tracer lives this long, then respawns
TRAIL_DECAY = 0.86           # 0.8 = short trails, 0.93 = long trails
ZOOM_END = 1.16              # push-in: 1.0 = none
GLOW_RGB = np.array([0.80, 0.93, 1.00], dtype=np.float32)
SEED = 3

rng = np.random.default_rng(SEED)
N_FRAMES = FPS * SECONDS
if TEST:
    N_FRAMES = FPS * 4

# ------------------------------------------------------------- inputs
cam = json.loads(Path(RENDER_CAMERA).read_text())
depth = np.load(RENDER_DEPTH)
base_img = np.asarray(Image.open(RENDER_RAW).convert("RGB")).astype(np.float32) / 255
H, W = depth.shape
assert base_img.shape[:2] == (H, W), "render and depth sizes differ: re-run step 3"

with rasterio.open(DEM_UTM) as src:
    dem = src.read(1)
    T = src.transform
    crs = src.crs
with rasterio.open(REM) as src:
    rem = src.read(1)
dem = np.where(np.isfinite(dem), dem, np.nanmin(dem))
dem = gaussian_filter(dem, DEM_SMOOTH_SIGMA) if DEM_SMOOTH_SIGMA > 0 else dem
rem = np.where(np.isfinite(rem), rem, 99.0)
GH, GW = dem.shape
PIX = abs(T.a)

# camera basis (same pinhole model forge3d uses)
o = np.array(cam["origin"], dtype=np.float64)
look = np.array(cam["look_at"], dtype=np.float64)
fwd = (look - o) / np.linalg.norm(look - o)
right = np.cross(fwd, [0.0, 1.0, 0.0]); right /= np.linalg.norm(right)
upv = np.cross(right, fwd)
tan_h = np.tan(np.radians(cam["fov_y"]) / 2)
aspect = W / H
cx, cy = cam["centre_utm"]
exag, hbase = cam["exaggeration"], cam["base_height"]


def project(E, N, z):
    """UTM easting/northing + elevation -> screen x, y and distance."""
    P = np.stack([E - cx, (z - hbase) * exag, cy - N], -1)
    v = P - o
    zf = v @ fwd
    sx = ((v @ right) / (zf * tan_h * aspect) + 1) / 2 * W
    sy = (1 - (v @ upv) / (zf * tan_h)) / 2 * H
    return sx, sy, np.linalg.norm(v, axis=-1), zf


# ------------------------------------------------------------- 1. water + flow field
rivers = gpd.read_file(RIVERS).to_crs(crs)
merged = linemerge(list(rivers.geometry.explode(index_parts=False)))
lines = list(merged.geoms) if hasattr(merged, "geoms") else [merged]

pts, tans = [], []
for ln in lines:                         # lines run upstream -> downstream
    n = max(3, int(ln.length // 60))
    d = np.linspace(0, ln.length, n)
    xy = np.array([[ln.interpolate(s).x, ln.interpolate(s).y] for s in d])
    t = np.gradient(xy, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    pts.append(xy); tans.append(t)
pts, tans = np.vstack(pts), np.vstack(tans)
tree = cKDTree(pts)

rows, cols = np.mgrid[0:GH, 0:GW]
gE, gN = T * (cols + 0.5, rows + 0.5)
dist_line, idx = tree.query(np.column_stack([gE.ravel(), gN.ravel()]), workers=-1)
dist_line = dist_line.reshape(GH, GW)
with rasterio.open(WATER_MASK) as src:       # open water found in step 2
    water = (src.read(1) == 1) & (dist_line < 2500)

# smooth flow directions (grid units: +col = east, +row = south)
tE = tans[idx, 0].reshape(GH, GW)
tN = tans[idx, 1].reshape(GH, GW)
vc = gaussian_filter(tE, 4)
vr = gaussian_filter(-tN, 4)
norm = np.hypot(vc, vr) + 1e-9
vc, vr = vc / norm, vr / norm
# channel profile: fast in the middle, slow at the banks
to_bank = distance_transform_edt(water) * PIX
speed = np.clip(to_bank / 350.0, 0.15, 1.0) ** 0.6
speed = gaussian_filter(speed, 1.5) * water
water_cells = np.argwhere(water & (speed > 0.2))
print(f"water cells: {len(water_cells):,}")


def spawn(n):
    c = water_cells[rng.integers(0, len(water_cells), n)]
    return (c[:, 1] + rng.random(n)).astype(np.float64), (c[:, 0] + rng.random(n)).astype(np.float64)


pc, pr = spawn(N_PARTICLES)
age = rng.integers(0, LIFE_FRAMES[1], N_PARTICLES)
life = rng.integers(*LIFE_FRAMES, N_PARTICLES)
jitter = 0.85 + 0.3 * rng.random(N_PARTICLES)


def to_screen(c, r):
    E = T.c + c * T.a
    N = T.f + r * T.e
    z = map_coordinates(dem, [r, c], order=1, mode="nearest")
    sx, sy, dist, zf = project(E, N, z)
    ix = np.clip(sx.astype(int), 0, W - 1)
    iy = np.clip(sy.astype(int), 0, H - 1)
    d_ok = np.nan_to_num(depth[iy, ix], nan=np.inf)
    vis = (zf > 0) & (sx >= 0) & (sx < W - 1) & (sy >= 0) & (sy < H - 1) & (dist < d_ok * 1.003 + 40)
    return sx, sy, vis, dist


def splat(buf, x, y, w):
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    for dx, dy, ww in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)),
                       (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        np.add.at(buf, (np.clip(y0 + dy, 0, H - 1), np.clip(x0 + dx, 0, W - 1)), w * ww)


trail = np.zeros((H, W), dtype=np.float32)
REF_DIST = float(np.nanpercentile(depth[int(H * 0.7)], 50))   # distance of the foreground
step_px = SPEED_M_PER_FRAME / PIX


def advance():
    """Move every tracer one frame downstream and paint its trail."""
    global pc, pr, age, life
    s = map_coordinates(speed, [pr, pc], order=1, mode="nearest") * jitter
    dc = map_coordinates(vc, [pr, pc], order=1, mode="nearest") * s * step_px
    dr = map_coordinates(vr, [pr, pc], order=1, mode="nearest") * s * step_px
    x_prev, y_prev, v_prev, _ = to_screen(pc, pr)
    pc, pr = pc + dc, pr + dr
    x_new, y_new, v_new, dist = to_screen(pc, pr)
    # fade in at birth and out at death so tracers never pop
    a = np.clip(age / 15, 0, 1) * np.clip((life - age) / 20, 0, 1) * (0.35 + 0.65 * s)
    # far water is squeezed into fewer pixels; dim distant tracers so the
    # river does not turn into a white sheet near the horizon
    a = a * np.clip(REF_DIST / dist, 0.15, 1.0) ** 1.6 * (W / 1920)
    ok = v_prev & v_new & (np.hypot(x_new - x_prev, y_new - y_prev) < 40)
    for k in np.linspace(0, 1, 5)[1:]:                      # sub-steps = smooth streaks
        xs = x_prev + (x_new - x_prev) * k
        ys = y_prev + (y_new - y_prev) * k
        splat(trail, xs[ok], ys[ok], a[ok] * 0.22)
    age += 1
    inside = map_coordinates(water.astype(np.float32), [pr, pc], order=0, mode="constant") > 0
    dead = (age >= life) | ~inside
    if dead.any():
        nc, nr = spawn(dead.sum())
        pc[dead], pr[dead] = nc, nr
        age[dead] = 0
        life[dead] = rng.integers(*LIFE_FRAMES, dead.sum())


# ------------------------------------------------------------- 2. labels (cartography)
to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)


def label_anchor(lon, lat, snap=False):
    E, N = to_utm.transform(lon, lat)
    if snap:                                  # put water labels ON the river line
        E, N = pts[tree.query([E, N])[1]]
    c, r = ~T * (E, N)
    z = dem[int(np.clip(r, 0, GH - 1)), int(np.clip(c, 0, GW - 1))]
    sx, sy, dist, zf = project(np.array([E]), np.array([N]), np.array([z]))
    ok = zf[0] > 0 and 0 <= sx[0] < W and 0 <= sy[0] < H
    return (float(sx[0]), float(sy[0])) if ok else None


LABELS = [  # (text, lon, lat, style)
    ("NIGER", 6.785, 7.930, "water"),
    ("BENUE", 6.812, 7.832, "water"),
    ("NIGER", 6.752, 7.735, "water"),
    ("LOKOJA", 6.7406, 7.7969, "place"),
    ("MOUNT PATTI", 6.7344, 7.8204, "peak"),
]
anchors = [(t, label_anchor(lon, lat, snap=(s == "water")), s) for t, lon, lat, s in LABELS]


# ------------------------------------------------------------- 3. typography
def font(names, size):
    for n in names:
        for folder in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", ""):
            try:
                return ImageFont.truetype(str(Path(folder) / n), int(size))
            except OSError:
                continue
    return ImageFont.load_default()


s = OUT_W / 1920
F_TITLE = font(["bahnschrift.ttf", "DejaVuSansCondensed-Bold.ttf"], 58 * s)
F_SUB = font(["segoeuib.ttf", "DejaVuSans-Bold.ttf"], 24 * s)
F_SMALL = font(["segoeui.ttf", "DejaVuSans.ttf"], 16 * s)
F_WATER = font(["georgiai.ttf", "segoeuii.ttf", "DejaVuSerif-Italic.ttf"], 24 * s)
F_PLACE = font(["bahnschrift.ttf", "DejaVuSansCondensed.ttf"], 19 * s)
F_FLOW = font(["segoeui.ttf", "DejaVuSans.ttf"], 15 * s)


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def spaced(text):
    return " ".join(text) if len(text) < 8 else "  ".join(text.split())


def draw_text_layer(img, t, crop):
    """Title, legend, labels and credits with timed fades."""
    x0, y0, cw, ch = crop
    k = OUT_W / cw
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)

    def fade(start, dur=0.9):
        return int(255 * ease((t - start) / dur))

    # labels: positions follow the push-in
    for text, pos, style in anchors:
        if pos is None:
            continue
        lx, ly = (pos[0] - x0) * k, (pos[1] - y0) * k
        a = fade(2.2 if style != "water" else 1.6)
        if style == "water":
            txt = spaced(text)
            tw = d.textlength(txt, font=F_WATER)
            tx = min(max(lx - tw / 2, 20 * s), OUT_W - tw - 20 * s)   # keep inside frame
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                d.text((tx + dx, ly - 14 * s + dy), txt, font=F_WATER, fill=(8, 20, 35, int(a * 0.55)))
            d.text((tx, ly - 14 * s), txt, font=F_WATER, fill=(210, 232, 248, a))
        else:
            r = 4 * s
            if style == "place":
                d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=(245, 245, 240, a), outline=(20, 30, 40, a))
            else:
                d.polygon([(lx, ly - r * 1.4), (lx - r * 1.2, ly + r), (lx + r * 1.2, ly + r)],
                          fill=(245, 245, 240, a))
            txt = "  ".join(text) if style == "place" else text
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):   # dark halo
                d.text((lx + 9 * s + dx, ly - 12 * s + dy), txt, font=F_PLACE, fill=(15, 20, 28, int(a * 0.8)))
            d.text((lx + 9 * s, ly - 12 * s), txt, font=F_PLACE, fill=(245, 245, 240, a))

    # title block
    a1, a2, a3 = fade(0.3), fade(0.9), fade(1.5)
    X, Y = 44 * s, 34 * s
    d.text((X, Y), TITLE, font=F_TITLE, fill=(238, 238, 234, a1))
    for txt, yy, fnt, col, al in ((SUBTITLE, Y + 76 * s, F_SUB, (222, 224, 220), a2),
                                  (CREDITS, Y + 114 * s, F_SMALL, (196, 202, 208), a3)):
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1), (0, 2)):     # halo over hills
            d.text((X + dx * s, yy + dy * s), txt, font=fnt, fill=(10, 14, 20, int(al * 0.7)))
        d.text((X, yy), txt, font=fnt, fill=col + (al,))

    # legend (same ramp as the render)
    a = fade(1.2)
    ramp = [(0.0, "#0a2340"), (1.0, "#123f66"), (3.0, "#2f6f9c"), (7.0, "#7ea6bd"),
            (12.0, "#c2cfcf"), (REM_MAX_M, "#f2efe6")]
    lw, lh = int(300 * s), int(10 * s)
    lx, ly = OUT_W - lw - int(48 * s), int(64 * s)
    stops = np.array([v for v, _ in ramp]) / REM_MAX_M
    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c in ramp])
    xs = np.linspace(0, 1, lw)
    bar = np.stack([np.interp(xs, stops, rgb[:, j]) for j in range(3)], -1)
    bar = np.repeat(bar[None], lh, 0).astype(np.uint8)
    bar_img = Image.fromarray(bar).convert("RGBA")
    bar_img.putalpha(a)
    over.alpha_composite(bar_img, (lx, ly))
    d.text((lx, ly - 26 * s), LEGEND_TITLE, font=F_SMALL, fill=(212, 214, 216, a))
    for val, txt in ((0, "River"), (10, "10 m"), (REM_MAX_M, f"{REM_MAX_M} m +")):
        tw = d.textlength(txt, font=F_SMALL)
        tx = lx + val / REM_MAX_M * lw - tw / 2
        tx = min(max(tx, lx), lx + lw - tw)
        d.text((tx, ly + lh + 7 * s), txt, font=F_SMALL, fill=(200, 204, 208, a))
    # flow key
    af = fade(2.8)
    fy = ly + lh + 40 * s
    d.line([(lx, fy), (lx + 46 * s, fy)], fill=(205, 232, 255, af), width=max(1, int(2 * s)))
    d.polygon([(lx + 52 * s, fy), (lx + 42 * s, fy - 5 * s), (lx + 42 * s, fy + 5 * s)], fill=(205, 232, 255, af))
    d.text((lx + 62 * s, fy - 10 * s), "Flow direction (time-lapse)", font=F_FLOW, fill=(200, 204, 208, af))

    img.alpha_composite(over)
    return img


# ------------------------------------------------------------- 4. frames -> MP4
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


out_path = OUTPUT / ("Lokoja_Confluence_flow_test.mp4" if TEST else ANIMATION.name)
cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
       "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
       "-movflags", "+faststart", str(out_path)]
enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

# push-in target: the confluence
conf = label_anchor(6.752, 7.785) or (W / 2, H / 2)
print("warming up the river...")
for _ in range(70):
    trail *= TRAIL_DECAY
    advance()

band_h = int(H * 0.30)
band = 1 - 0.55 * np.clip(1 - np.linspace(0, 1, band_h), 0, 1) ** 1.3
for f in range(N_FRAMES):
    t = f / FPS
    trail *= TRAIL_DECAY
    advance()
    core = np.minimum(trail, 1.5)
    sharp = gaussian_filter(core, 0.7 * W / 1920)          # crisp streak cores
    soft = gaussian_filter(core, 3.5 * W / 1920)           # gentle sheen around them
    glow = sharp * 1.35 + soft * 0.35
    frame = base_img + (1 - np.exp(-glow))[..., None] * GLOW_RGB * 0.95
    frame = np.clip(frame, 0, 1)

    # slow, eased push-in toward the confluence
    z = 1 + (ZOOM_END - 1) * ease(t / SECONDS)
    cw, ch = W / z, H / z
    pull = ease(t / SECONDS) * 0.35
    fx = W / 2 + (conf[0] - W / 2) * pull
    fy = H / 2 + (conf[1] - H / 2) * pull
    x0 = float(np.clip(fx - cw / 2, 0, W - cw)); y0 = float(np.clip(fy - ch / 2, 0, H - ch))
    frame[:band_h] *= band[:, None, None]       # dark band behind the title
    img = Image.fromarray((frame * 255).astype(np.uint8))
    img = img.resize((OUT_W, OUT_H), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch)).convert("RGBA")

    # soft dark band at top for the title
    img = draw_text_layer(img, t, (x0, y0, cw, ch))
    # fade in from black / out at the end for a clean loop
    fade_k = ease(t / 0.6) * ease((SECONDS - t) / 0.6) if not TEST else ease(t / 0.6)
    arr = (np.asarray(img.convert("RGB")).astype(np.float32) * fade_k).astype(np.uint8)
    enc.stdin.write(arr.tobytes())
    if f == int(FPS * 8) or (TEST and f == N_FRAMES - 1):
        Image.fromarray(arr).save(OUTPUT / "Lokoja_Confluence_flow_still.png")
    if f % FPS == 0:
        print(f"  {t:4.0f} s / {SECONDS} s", flush=True)

enc.stdin.close()
enc.wait()
print("Animation saved:", out_path)
