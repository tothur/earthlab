"""ICE-7G_NA (VM7), with ICE-NADI-1 in North America -> the moving part of the scene, on the model's own 1 degree grid.

Per time step (21 ... 0 ka, every 500 years), three fields:
  dB  change of the solid ground relative to the sea at that time, against today (m): sea level and rebound together
  H   ice thickness (m)
  M   signed distance to the ice margin (km, + inside), so that a margin moves between two steps instead of fading

Where ice stands above the sea, ICE-7G's Topo is the ice surface.  Where Topo < 0 under ice (thin or floating ice) the files are
mixed: some cells hold the ice surface, others the seafloor.  Both readings are worked out for those cells and the one that fits
the smooth field around it is kept.  The cells that fit neither way (mostly the Antarctic grounding lines) are filled from
their neighbours; their number is printed and kept in meta.

In North America the fields are those of ICE-NADI-1 (Lucas et al. 2026, preprint), averaged from 0.35 to 1 degree and joined to
ICE-7G over some 6 degrees.  Its smaller ice sheet leaves the sea up to 24 m higher than ICE-7G does; that difference, the mean over
the low-latitude deep ocean, is taken off, so that sea level is ICE-7G's everywhere.  The figures in "series" are ICE-7G's alone.

Fields are stored as cubic B-spline coefficients: the viewer's smooth interpolation then passes through the model's values.
Writes data/coarse.webp (43 rows of tiles, see meta) and the "coarse" and "series" parts of data/meta.json.
usage: python pipeline/coarse.py
"""
import gzip, json, os
import numpy as np, netCDF4 as nc
from PIL import Image, ImageDraw
from scipy.ndimage import spline_filter1d, median_filter, distance_transform_edt, gaussian_filter
from scipy.interpolate import RegularGridInterpolator
from scipy.spatial import cKDTree

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TIMES = [21 - 0.5 * i for i in range(43)]
NY, NX = 180, 360
lat = 89.5 - np.arange(NY); lon = -179.5 + np.arange(NX)          # north at the top, west at the left
AREA = np.cos(np.radians(lat))[:, None] * np.ones(NX) * 111.195e3 ** 2


def read(t):
    d = nc.Dataset("m", memory=gzip.open(f"raw/ice7g/I7G_NA.VM7_1deg.{t:g}.nc.gz").read())
    return [np.roll(np.ma.filled(d[k][:], np.nan).astype(float)[::-1], 180, axis=1) for k in ("stgit", "Topo", "Topo_Diff")]


H0, T0, _ = read(0)
OCEAN = T0 < -1500


def local_median(a, k):
    p = np.pad(np.pad(a, ((0, 0), (6, 6)), mode="wrap"), ((6, 6), (0, 0)), mode="edge")
    return median_filter(p, k)[6:-6, 6:-6]


def nearest_fill(a, bad):
    w = np.pad(bad, ((0, 0), (NX // 2, NX // 2)), mode="wrap")
    i = distance_transform_edt(w, return_distances=False, return_indices=True)[:, :, NX // 2:-(NX // 2)]
    return a[i[0], (i[1] - NX // 2) % NX]


def ground_change(H, T, D):
    """Topo_Diff less the change of ice, choosing the reading of the ambiguous cells (see above)."""
    at, a0 = (T < 0) & (H > 0), (T0 < 0) & (H0 > 0)
    C = np.array([D - np.where(at, i * H, H) + np.where(a0, j * H0, H0) for i in (0, 1) for j in (0, 1)])
    unsure = at | a0
    a = np.where(unsure, nearest_fill(C[0], unsure), C[0])
    for _ in range(6):
        m = local_median(a, 5)
        a = np.where(unsure, np.take_along_axis(C, np.abs(C - m).argmin(0)[None], 0)[0], C[0])
    m = local_median(a, 5)
    bad = np.abs(a - m) > 80 + 0.4 * np.abs(m)
    if bad.any(): a = np.where(bad, 0.5 * nearest_fill(a, bad) + 0.5 * m, a)
    return a, int(bad.sum())


lo, la = np.meshgrid(np.radians(lon), np.radians(lat))
XYZ = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)


def signed_distance(ice):
    d = np.zeros((NY, NX))
    for inside, s in ((True, 1), (False, -1)):
        here, other = ice == inside, ice != inside
        c, _ = cKDTree(XYZ[other]).query(XYZ[here], workers=-1)
        d[here] = s * 2 * np.arcsin(np.minimum(c / 2, 1)) * 6371
    return np.clip(d, -400, 400)


def coeffs(a):
    a = spline_filter1d(a, 3, axis=1, mode="grid-wrap")
    return spline_filter1d(a, 3, axis=0, mode="mirror")


# ICE-NADI-1: bare ground against the sea of the time, and ice, on a 512 x 1024 Gaussian grid
NADI = [nc.Dataset(f"raw/icenadi/ICE-NADI-1{k}.nc") for k in ("_paleotopography", "")]
NT, NLA, NLO = np.array(NADI[1]["time"][:]), np.array(NADI[1]["lat"][:, 0], float), np.array(NADI[1]["lon"][0], float)
FLIP = 1 if NLA[0] < NLA[-1] else -1


def nadi(name, t):
    d = NADI[name == "ice_thickness"][name]; i = int(np.argmin(np.abs(NT - t))); assert abs(NT[i] - t) < 1e-6
    a = np.ma.filled(d[i], np.nan).astype(float)[::FLIP]; assert np.isfinite(a).all()
    a = np.concatenate([a[:1], a, a[-1:]]); a = np.concatenate([a, a[:, :1]], 1)
    f = RegularGridInterpolator((np.concatenate([[-90.01], NLA[::FLIP], [90.01]]), np.append(NLO, 360.0)), a); o = np.arange(-1, 2) / 3
    p = np.meshgrid((lat[:, None] + o).ravel(), (lon[:, None] + o).ravel() % 360, indexing="ij"); return f(tuple(p)).reshape(NY, 3, NX, 3).mean((1, 3))


NBED = nadi("paleotopography", 0); FAR = OCEAN & (np.abs(lat)[:, None] < 40)
_im = Image.new("L", (NX, NY)); ImageDraw.Draw(_im).polygon([(x + 179.5, 89.5 - y) for x, y in ((-156, 38), (-156, 75), (-146, 86), (-62, 86), (-58, 83.4), (-61, 82), (-66, 80.8), (-72, 79),
    (-75, 77.5), (-74, 75.5), (-67, 73), (-61, 69), (-57, 65), (-53, 60), (-45, 55), (-45, 38))], fill=255)
WNA = gaussian_filter(np.asarray(_im) / 255.0, 3.0); shift = []


def in_north_america(t, dB, H, M):
    d, h = nadi("paleotopography", t) - NBED, nadi("ice_thickness", t); h = np.where(h >= 10, h, 0)
    o = float(np.average((dB - d)[FAR], weights=AREA[FAR])); shift.append(round(o, 1)); mix = lambda a, b: a * (1 - WNA) + b * WNA
    return mix(dB, d + o * (t > 0)), mix(H, h), mix(M, signed_distance(h > 0))


out, series, nbad, jumps = [], [], [], []
for t in TIMES:
    H, T, D = read(t)
    dB, n = ground_change(H, T, D)
    if t == 0: dB[:] = 0
    nbad.append(n); jumps.append(float(np.abs(np.diff(dB, axis=1)).max()))
    ice = H >= 10
    vol = float((H * AREA).sum() / 1e15)
    # the sea's volume locked up in the extra ice, over today's ocean, and the mean change over the deep ocean
    eq = float(((H - H0) * AREA).sum() * 0.917 / AREA[T0 < 0].sum())
    series.append(dict(ka=t, ice=round(vol, 2), sea=round(-eq, 1), rsl=round(-float(np.average(dB[OCEAN], weights=AREA[OCEAN])), 1),
                       icearea=round(float(AREA[ice].sum() / 1e12), 2)))
    out.append(tuple(coeffs(a) for a in in_north_america(t, dB, np.where(ice, H, 0), signed_distance(ice))))
A = np.array(out)                                                # time, field, y, x
scale = [dict(name=n, off=float(np.floor(A[:, k].min())), step=s) for k, (n, s) in enumerate((("dB", 0.05), ("H", 0.25), ("M", 0.05)))]
cols = 7; rows = 7
img = np.zeros((rows * NY, 3 * cols * NX, 3), np.uint8)          # three fields side by side, each a 7 x 7 sheet of steps
for k, sc in enumerate(scale):
    q = np.round((A[:, k] - sc["off"]) / sc["step"]); assert q.min() >= 0 and q.max() < 65536, (sc, q.max())
    q = q.astype(np.uint16)
    for i in range(len(TIMES)):
        y, x = (i // cols) * NY, k * cols * NX + (i % cols) * NX
        img[y:y + NY, x:x + NX, 0] = q[i] >> 8; img[y:y + NY, x:x + NX, 1] = q[i] & 255
# today's ground without its ice, on the same grid (B of the first two sheets): the base of the vanished ice sheets' surface
b0 = T0 - np.where((T0 < 0) & (H0 > 0), 0, H0)
sc0 = dict(name="B0", off=-9000.0, step=0.5); q = np.round((gaussian_filter(b0, 0.8, mode=("nearest", "wrap")) - sc0["off"]) / sc0["step"]).astype(np.int64); assert q.min() >= 0 and q.max() < 65536
img[:NY, :NX, 2] = q >> 8; img[:NY, cols * NX:cols * NX + NX, 2] = q & 255
Image.fromarray(img).save("data/coarse.webp", lossless=True, quality=100, method=5, exact=True)
p = "data/meta.json"; meta = json.load(open(p)) if os.path.exists(p) else {}
meta["coarse"] = dict(file="coarse.webp", nx=NX, ny=NY, cols=cols, rows=rows, times=TIMES, fields=scale, base=sc0)
meta["series"] = series; meta["coarse"]["filled"] = nbad
json.dump(meta, open(p, "w"))
np.save("raw/coarse_values.npy", np.array([[x for x in o] for o in out], np.float32))
print("ICE-NADI-1 taken lower by, m", shift); print("filled cells per step", nbad); print("steepest step between neighbours, m", [round(j) for j in jumps])
for s in series[::4]: print(s)
print("coarse.webp", os.path.getsize("data/coarse.webp") // 1000, "kB")
