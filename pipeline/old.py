"""The older epoch: 191,000 to 21,000 years ago -> data/old_{coarse,na,eu,southgl,souths,alps}.webp and meta.old (vegetation and climate: old_land.py).

Same kinds of fields as for the last 21,000 years, so the viewer can swap one set for the other; the layer for 21 ka is a copy of theirs, the last one is today.
There is no single reconstruction of this span to take over.  What is known separately is put together here:

  sea level   Spratt & Lisiecki 2016 (a stack of seven records).  It is smoothed and puts the Eemian high stand too low and too late, so from 138 to 109 ka the curve
              follows corals: up through today's level at 129.5 ka (Rohling 2019), about 6 m until 118.5 ka (published values run from 1 to 9 m).
  where       outlines mapped by Batchelor et al. 2019: MIS 6, 5d, 5c, 5b, 5a, 4, and 45, 40, 35, 30 ka; NADI-1 and DATED-1 from 25 ka.  Their one MIS 6 outline is the largest
              extent at any time between 190 and 132 ka: it is used in full from 160 to 136 ka.  Before and after, a simulation (Scherrenberg et al. 2024) says how the
              edge moved, corrected by what separates it from the outline at 140 ka.
  how thick   a stiff-ice profile behind each edge, one factor per time step for all northern ice, set so that all ice together accounts for the sea level.
  Greenland   today's ice; in cold times the mapped outline and ICE-7G's glacial thickness; in the Eemian the mean of 15 runs (Larson et al., preprint).
  Antarctica  one history (nn60057) of the 18 published by the GSM group, chosen because West Antarctica goes on the Amundsen side while the Ronne and Ross
              Ice Shelves live on, as the Skytrain ice core asks (Wolff et al. 2025).  Snapshots; in between, weighted by its own volume, known every 100 years.
  ground      an elastic plate over a relaxing mantle under the northern ice, fitted to ICE-7G over the last 21,000 years; in Antarctica the history's own bed.
  the Alps    Seguinot et al. 2018 back to 119 ka; before that no simulation exists: the state at a time with the same sea level stands in.
usage: python pipeline/old.py"""
import json, os, sys, time
import numpy as np, netCDF4 as nc
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates, spline_filter1d, binary_closing
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import shp, margins as MG, south as SO
Image.MAX_IMAGE_PIXELS = None
TIMES = [191, 187, 183, 179, 175, 171, 167, 163, 159, 155, 151, 147, 143, 140, 138, 136] + list(range(134, 114, -1)) + [113, 111, 109, 105, 101, 97, 93, 89, 85, 81, 77, 73, 69, 65, 61, 57, 53, 49, 45, 41, 37, 33, 30, 27, 25, 23, 21]
META = json.load(open("data/meta.json")); RE, C = 6371.0, 12.0; NW = 1000                       # the working grid: north pole, equal area, 12 km, lon 0 down
g = (np.arange(NW) + .5) * C - NW * C / 2; X, Y = np.meshgrid(g, g[::-1]); LO, LA = MG.unlaea(X, Y, 0); AREA = C * C * 1e6       # m2 a cell
smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))
lat = 89.5 - np.arange(180); lon = -179.5 + np.arange(360); GLO, GLA = np.meshgrid(lon, lat); M_ICE = 0.917 * 1e-15 / 361.8e12 * 1e15       # m of sea level for a m3 of ice
to_xy = lambda lo, la: MG.laea(lo, la, 0)
def from_work(a, lo, la, order=1): x, y = to_xy(lo, la); return map_coordinates(a, [(NW * C / 2 - y) / C - .5, (x + NW * C / 2) / C - .5], order=order, mode="nearest")
def from_deg(a, lo, la): q = np.pad(np.pad(a, ((0, 0), (2, 2)), mode="wrap"), ((2, 2), (0, 0)), mode="edge"); return map_coordinates(q, [89.5 - la + 2, lo + 179.5 + 2], order=1, mode="nearest")
def sdist(m, c=C): return (distance_transform_edt(m) - distance_transform_edt(~m)) * c if m.any() else np.full(m.shape, -4000.0)

# ---- sea level ----
_s = np.genfromtxt([l for l in open("raw/old/sea/spratt2016.txt") if l[:1].isdigit()], usecols=(0, 1, 2)); SL21 = META["series"][0]["sea"]
_hand = np.array([(138, -122), (136, -122), (135, -119), (134, -111), (133, -96), (132, -73), (131, -44), (130, -14), (129, 2), (128, 5), (127, 6), (119, 6), (118, 4), (117, -3), (116, -12), (115, -20), (113, -35), (111, -45), (109, -45)], float)[::-1]
def sea(t):
    s = np.interp(t, _s[:, 0], _s[:, 1]); a = np.interp(t, _hand[:, 0], _hand[:, 1]); w = smooth(107, 109, t) * (1 - smooth(138, 141, t)); s = s * (1 - w) + a * w
    return float(s + (SL21 - np.interp(21, _s[:, 0], _s[:, 1])) * (1 - smooth(21, 30, t)))
def sea_sd(t): return float(np.interp(t, _s[:, 0], _s[:, 2]))
YT = np.array(META["coarse"]["times"]); YS = np.array([q["sea"] for q in META["series"]])
def twin(t): i = int(np.argmin(np.abs(YS[:33] - min(sea(t), 0)))) if sea(t) < -1.5 else 42; return i           # step of the last 21,000 years with the same sea level

# ---- regions and mapped outlines ----
def poly(p):
    q = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(p, p[1:] + p[:1]) for t in np.linspace(0, 1, 40, endpoint=False)]; x, y = to_xy(*np.array(q).T)
    im = Image.new("L", (NW, NW)); ImageDraw.Draw(im).polygon([((a + NW * C / 2) / C - .5, (NW * C / 2 - b) / C - .5) for a, b in zip(x, y)], fill=1); return np.asarray(im).astype(bool)
NAM = poly(MG.SETS["na"]["domain"]); GRL = (LO > -75) & (LO < -11) & (LA > 57) & ~NAM & ~((LO > -27) & (LA < 68)); EAS = (LO > -27) & (LO < 118) & (LA > 45) & ~GRL; ESI = ((LO > 140) | (LO < -156)) & (LA > 69) & ~NAM
REG = dict(nam=NAM, grl=GRL, eas=EAS, esi=ESI)


def outline(name):
    """The mapped ice of one time slice on the working grid.  Left out: the mountain ice of Siberia, which the maps of the last 21,000 years do not have either."""
    todo = []
    for r in (r for s in shp.shapes(f"raw/old/outlines/{name}.shp") for r in s):
        lo, la = MG.dated_ll(r)
        if la.min() < 35: continue                                # the 45 ka file also holds rings of the southern hemisphere
        c = r.mean(0) / 1000; cx, cy = np.degrees(np.arctan2(c[0], -c[1])), np.hypot(*c); big = abs(float(np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]))) / 2e12
        if 97 < cx < 175 and not (big > 1 and cy < 2600) and cy > 1800: continue
        if big < 0.001 or (cx > 60 and cy > 3300): continue      # and of the Altai
        x, y = to_xy(lo, la); a = float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1])) / 2; todo.append((abs(a), a < 0, (x + NW * C / 2) / C - .5, (NW * C / 2 - y) / C - .5))
    im = Image.new("L", (NW * 2, NW * 2)); d = ImageDraw.Draw(im)
    for _, s, x, y in sorted(todo, key=lambda t: -t[0]): d.polygon(list(zip((2 * x + .5).tolist(), (2 * y + .5).tolist())), fill=1 if s else 0)
    return np.asarray(im).reshape(NW, 2, NW, 2).mean((1, 3)) >= .5


def late(age):
    """NADI-1 and DATED-1 together."""
    im = Image.new("L", (NW, NW)); d = ImageDraw.Draw(im); f = next(os.path.join(r, f"TS{age}_mc") for r, _, fs in os.walk("raw/dated/shp") if f"TS{age}_mc.shp" in fs); todo = []
    for path, ll in ((MG.SETS["na"]["file"](age), lambda r: (r[:, 0], r[:, 1])), (f, MG.dated_ll)):
        for r in (r for s in shp.shapes(path + ".shp") for r in s): x, y = to_xy(*ll(r)); a = float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1])) / 2; todo.append((abs(a), a < 0, x, y))
    for _, s, x, y in sorted(todo, key=lambda t: -t[0]): d.polygon(list(zip(((x + NW * C / 2) / C - .5).tolist(), ((NW * C / 2 - y) / C - .5).tolist())), fill=1 if s else 0)
    return np.asarray(im).astype(bool)


# ---- the simulation of the northern ice (Scherrenberg et al. 2024): oblique stereographic grids; centre and angle fitted to the real terrain (correlation 0.99) ----
def ob(lo, la, lm, ph, al):
    k = (1 + np.cos(np.radians(al))) / 2; l, f, p = np.radians(lo - lm), np.radians(la), np.radians(ph); q = 2 * 6371221.0 * k / (1 + np.sin(p) * np.sin(f) + np.cos(p) * np.cos(f) * np.cos(l))
    return q * np.cos(f) * np.sin(l), q * (np.cos(p) * np.sin(f) - np.sin(p) * np.cos(f) * np.cos(l))
SIM = dict(nam=("NAM", (265, 62, 21.97), 4e4), eas=("EAS", (40, 70, 20.43), 4e4))
def simulated(key, t):                                            # thickness on the working grid at one of its own times
    n, p, dx = SIM[key]; d = nc.Dataset(f"raw/old/nh/fields_{n}.nc"); x, y = ob(LO, LA, *p); h = np.ma.filled(d["Hi"][156 - t // 5], 0)
    return map_coordinates(h, [(y - float(d["y"][0])) / dx, (x - float(d["x"][0])) / dx], order=1, mode="constant") * REG[key]


def tile_edges():
    """Edge of the ice 21,000 years ago as drawn from the other set: its mapped layers, joined to ICE-7G."""
    V = np.load("raw/coarse_values.npy", mmap_mode="r"); D = MG.ice7g(21, LO, LA, V); W = 0 * D
    for k, E in META["margins"].items():
        a = np.asarray(Image.open(f"data/edge_{k}.webp").convert("RGB")); h, w = a.shape[0] // E["rows"], a.shape[1] // E["cols"]; l = E["layers"] - 1; x, y = MG.laea(LO, LA, E["lon0"]); q = [(E["y1"] - y) / 6 - .5, (x - E["x0"]) / 6 - .5]
        s = map_coordinates(a[:h, :w, 0].astype(float), q, order=1, mode="constant", cval=1) - 128; m = map_coordinates(a[l // 3 // E["cols"] * h:, l // 3 % E["cols"] * w:][:h, :w, l % 3].astype(float), q, order=1, mode="constant") / 255
        s = np.where(s > 90, 90 + (s - 90) * 8, s); D = D * (1 - m) + s * m; W = np.maximum(W, m)
    return D


def shrunk(D, u, m): return D - (1 - u) * (max(float(D[m].max()), 0) + 30)        # an ice sheet melting back to its middle: u 1 whole ... 0 gone


def fraction(t):                                                  # ice of North America and of Eurasia left, against 136 ka, from the sea level less Antarctica and Greenland
    n = lambda q: max(-sea(q) - ant(q) - gre(q), 0); f = min(n(t) / n(136), 1); return f, float(np.clip((f - .22) / .78, 0, 1))


_gv = np.array([l.split()[:2] for l in open("raw/old/gsm/idatVolAr.nn60057") if not l.startswith("#")], float); _g = nc.Dataset("raw/old/gsm/idHF.nn60057.nc"); GT = -np.array(_g["time"][:]); _dar = np.array(_g["darea"][:])
def above(i): h, b, s = np.array(_g["h"][i]), np.array(_g["hb"][i]), np.array(_g["sealev"][i]); return float((np.maximum(h - np.maximum(s - b, 0) * 1.13, 0) * (np.array(_g["maskwater"][i]) < .5) * _dar).sum()) * .917 / 361.8e12
GVAF = np.array([above(i) for i in range(len(GT))]); GVAF -= GVAF[-1]
def between(t):
    """Two snapshots of the Antarctic history around t and the weight of the second, by its own volume."""
    i = int(np.searchsorted(-GT, -t, side="right")) - 1; i = min(max(i, 0), len(GT) - 2); v = lambda q: float(np.interp(-q, _gv[:, 0], _gv[:, 1])); a, b = v(GT[i]), v(GT[i + 1]); lin = (GT[i] - t) / (GT[i] - GT[i + 1])
    return i, float(np.clip((v(t) - a) / (b - a), 0, 1)) if abs(b - a) > .08 else lin
def ant(t): i, w = between(t); return float(GVAF[i] * (1 - w) + GVAF[i + 1] * w)          # m of sea level above today's
RUNS = [396, 397, 398, 399, 400, 401, 403, 404, 406, 407, 408, 409, 428, 429, 430]
_lv = [nc.Dataset(f"raw/old/gris/vol{r}.nc") for r in RUNS]; _lv = np.mean([np.interp(np.arange(-150, -99, .25), np.array(d["time_ice"][:]) / 1000, np.array(d["V_sle"][:])) for d in _lv], 0)
def eem(t): v = np.interp(-t, np.arange(-150, -99, .25), _lv); return float(np.clip((8.3 - v) / (8.3 - _lv.min()), 0, 1)) if 116 < t < 132 else 0.0      # 1 when Greenland is smallest
cold = lambda t: float(np.clip(-sea(t) / 115, 0, 1))
def gre(t): return 1.6 * cold(t) - 2.65 * eem(t)

ANCH = [(112, "MIS5d_best_estimate"), (108, "MIS5d_best_estimate"), (102, "MIS5c_best_estimate"), (97, "MIS5c_best_estimate"), (91, "MIS5b_best_estimate"), (87, "MIS5b_best_estimate"), (82, "MIS5a_best_estimate"), (76, "MIS5a_best_estimate"),
        (67, "MIS4_best_estimate"), (62, "MIS4_best_estimate"), (50, "45ka_best_estimate"), (45, "45ka_best_estimate"), (40, "40ka_best_estimate"), (35, "35ka_best_estimate"), (30, "30ka_best_estimate"), (25, 25), (23, 23), (21, 21)]
G = {}
def edge(t):
    """Signed distance to the edge of the northern ice, km, on the working grid."""
    if t == 21: return G["d21"]
    out = np.full((NW, NW), -4000.0)
    if t >= 126:
        for k in ("nam", "eas", "esi"):
            d6 = G["d", "MIS6_best_estimate", k]; f = fraction(t)[0 if k == "nam" else 1] if t < 136 else 1.0
            if k == "esi": u = float(smooth(168, 156, t)) if t >= 136 else f; out = np.maximum(out, shrunk(d6, u, ESI)) if u > .03 else out; continue
            if t >= 136:
                a = int(t // 5 * 5); w = (t - a) / 5; base = G["s", k, a] * (1 - w) + (G["s", k, a + 5] * w if w else 0); lam = .35 + .65 * float(smooth(191, 160, t)); D = base + lam * (d6 - G["s", k, 140])
                if t <= 160: D = D * .3 + d6 * .7
            else:                                                 # the end of the ice age: the simulation's own retreat, but at the pace of the sea level
                q = .68 if k == "nam" else .35; mid = G["s", k, 130 if k == "nam" else 135] + q * (d6 - G["s", k, 140]) - (0 if k == "nam" else 250); D = mid + (d6 - mid) * (f - q) / (1 - q) if f > q else shrunk(mid, (f / q) ** .4, REG[k])      # volume goes with about the 2.5th power of the width
                if f < .02: continue
            out = np.maximum(out, D)
    elif t < 117.5:
        A = ANCH; i = next((i for i in range(len(A)) if A[i][0] <= t), 0)
        for k in ("nam", "eas"):
            if i == 0 and t > 112: D = shrunk(G["d", A[0][1], k], float(smooth(118, 112, t)), REG[k])
            else: w = (A[i - 1][0] - t) / (A[i - 1][0] - A[i][0]) if i else 1.0; D = G["d", A[i][1], k] * w + (G["d", A[i - 1][1], k] * (1 - w) if w < 1 else 0)
            out = np.maximum(out, D)
    warm, e = G["d0"], eem(t); cs = float(smooth(.12, .55, cold(t))); D = warm * (1 - cs) + G["dGc"] * cs + e * G["dEem"]; out = np.maximum(out, np.where(GRL | G["near"], D, -4000))
    m = out > 0; seam = G["seam"]; m |= binary_closing(m, np.ones((3, 3)), iterations=2) & seam; return np.where(G["any"], sdist(m), np.minimum(sdist(m), -20.0))


PROFILE = lambda D: 126 * np.sqrt(np.clip(D, 0, 1100))
def step(t):
    """-> edge (km), thickness (m) on the working grid, factor of the profile, volumes (m of sea level: North America, Eurasia, Greenland)."""
    D = edge(t); i = twin(t); V = G["V"]; inside = D > 0; G21 = from_deg(np.maximum(V[0, 1], 0), LO, LA); vol = lambda h, m=True: float((h * m).sum()) * AREA * M_ICE
    if t == 21: H = G21 * inside; return D, H, 0, (vol(H, NAM), vol(H, EAS), vol(H, GRL) - G["vg0"]), G21
    hg = np.maximum(G["h0"] * (1 - cold(t)) + np.maximum(G21, G["h0"]) * cold(t) + eem(t) * G["hEem"], 0); hg = np.where(D > 0, np.clip(hg, .45 * PROFILE(D), np.maximum(1.15 * PROFILE(D), G["h0"])), 0) * GRL
    P = PROFILE(D) * ~GRL * np.where(ESI, .45, 1) * np.where(EAS, G["eas"] if t >= 126 else 1, 1); want = max(-sea(t) - ant(t) - gre(t), 0); p = vol(P); c = float(np.clip(want / max(p, 1e-6), .3, 1.0)); H = gaussian_filter(c * P, 1.5) * (D > 0) + hg
    if t < 30: w = float(1 - smooth(21, 30, t)); H = np.where(D > 0, H * (1 - w) + np.where(G21 > 0, G21, H) * w, 0)
    return D, H, c, (vol(H, NAM), vol(H, EAS), vol(H, GRL) - G["vg0"]), want


def bed_response(load):
    """Elastic plate (132 km) over a mantle that relaxes in TAU years.  load(t): m of ice, on 48 km cells -> depression at every time asked for."""
    n = NW // 4; dx = C * 4; k = np.fft.fftfreq(2 * n, dx) * 2 * np.pi; K = 1 / (1 + (np.hypot(*np.meshgrid(k, k)) * 132.0) ** 4); eq = lambda h: np.real(np.fft.ifft2(np.fft.fft2(np.pad(h, ((0, n), (0, n)))) * K))[:n, :n] * 910 / 3300
    out, w, dt = {}, eq(load(191)), .5
    for t in np.arange(191, -dt / 2, -dt): w = w + (eq(load(t)) - w) * (1 - np.exp(-dt / TAU)); out[round(float(t), 1)] = w.copy()
    return out
TAU = 4.0


def grids():                                                      # the boxes of the two edge maps: (lon0, x0, y1, w, h)
    return dict(na=(-95, -3300, 480, 6600, 6360), eu=(0, -1800, 1200, 5400, 6360))


def sheet(path, A, cols):                                         # three layers to a panel
    n, h, w = A.shape; p = -(-n // 3); rows = -(-p // cols); im = np.zeros((rows * h, cols * w, 3), np.uint8)
    for k in range(n): j = k // 3; im[j // cols * h:(j // cols + 1) * h, j % cols * w:(j % cols + 1) * w, k % 3] = A[k]
    Image.fromarray(im).save(path, lossless=True, quality=80, method=5, exact=True); print(path, im.shape, round(os.path.getsize(path) / 1e6, 2), "MB", flush=True); return cols, rows
code = lambda d: np.clip(np.round(128 + np.where(d > 90, 90 + (d - 90) / 8, d)), 1, 255).astype(np.uint8)


def antarctica(t):
    """-> code of the distance to the grounding line (8 km), surface height + 200 (16 km), change of the bed in the history (1 degree grid below 55 S)."""
    S = G["S"]; P = lambda a: map_coordinates(a.astype(float), [(2800 - SO.Y) / 40, (SO.X + 2800) / 40], order=1, mode="nearest"); i, w = between(t)
    def one(i):
        h, b, s = (np.array(_g[k][i], float) for k in ("h", "hb", "sealev")); s = float(s.mean()); gr = (np.array(_g["maskwater"][i]) < .5) & ((h > 10) | (b > s)); return SO.sdist(P(np.where(gr, 1.0, 0.0)) > .5), P(h), P(b)
    a, b = one(i), one(i + 1); d, h, bed = (p * (1 - w) + q * w for p, q in zip(a, b)); dB = bed - S["b0"] - sea(t); D = S["d0"] + d - S["dm0"]
    D = np.where(S["gr"] & (S["b"] > 50), np.maximum(D, S["d0"]), D); w21 = float(1 - smooth(21, 30, t)); D = D * (1 - w21) + S["D21"] * w21
    H = np.maximum(S["t"] + h - S["h0"], 0); Hf = np.maximum(-(S["b"] + dB), 0) * SO.RHO; cap = 126 * np.sqrt(np.maximum(D, 0)); rock = (S["b"] > 0) & ~S["ice"]; old = S["ice"] & ~S["fl"]
    H = np.where(D <= 0, 0, np.where(rock, np.maximum(h - S["h0"], 0), np.where(old, np.minimum(np.maximum(H, Hf + 15), np.maximum(S["t"], Hf + cap) + 400), np.clip(h, Hf + .3 * cap, Hf + cap))))
    shelf = np.where(S["fl"], np.maximum(S["t"], 0) * (h > 40), h) * (S["ice"] | S["fl"]); Z = np.where((D > 0) | (S["b"] + dB > 0), S["b"] + dB + H, (1 - 1 / SO.RHO) * shelf)
    Z = gaussian_filter(Z, 2); Z = Z.reshape(380, 4, 380, 4).mean((1, 3)); Z = Z * (1 - w21) + S["Z21"] * w21 if t > 21 else S["Z21"]; q = code(D.reshape(760, 2, 760, 2).mean((1, 3))) if t > 21 else S["g21"]
    lo, la = GLO[145:], GLA[145:]; f = np.radians(-la); r = SO._t(f) / SO.KT; x, y = r * np.sin(np.radians(lo)), r * np.cos(np.radians(lo)); dd = map_coordinates(gaussian_filter(bed - S["b0"], 12), [(3040 - y) / 4 - .5, (x + 3040) / 4 - .5], order=1, mode="constant")
    a2 = 16e-6; return q, np.round(Z + 200).clip(0, 8191).astype(np.uint16), dd, (t, round(ant(t), 2), round(float(((D > 0) & S["ice"]).sum() * a2), 2), round(float(((D <= 0) & old & (shelf > 40)).sum() * a2), 2), round(float(((D <= 0) & old & (shelf <= 40)).sum() * a2), 2))


def main():
    t0 = time.time(); V = np.array(np.load("raw/coarse_values.npy")); from scipy.ndimage import spline_filter1d as sf
    val = lambda a: (lambda p: (lambda q: (q[:, :-2] + 4 * q[:, 1:-1] + q[:, 2:]) / 6)((p[:-2] + 4 * p[1:-1] + p[2:]) / 6))(np.pad(np.pad(a, ((0, 0), (1, 1)), mode="wrap"), ((1, 1), (0, 0)), mode="reflect"))
    G["V"] = np.array([[val(V[i, k]) for k in range(3)] for i in range(len(V))]); G["d21"] = tile_edges(); near = lambda m, k: distance_transform_edt(~m) * C < k
    with ProcessPoolExecutor(9, mp_context=get_context("fork")) as ex:
        names = ["MIS6_best_estimate", "MIS6_min", "MIS6_max"] + sorted({n for _, n in ANCH if isinstance(n, str)}); O = dict(zip(names, ex.map(outline, names))); O.update({n: late(n) for n in (25, 23)}); O[21] = G["d21"] > 0
        jobs = [(k, t) for k in SIM for t in range(125, 200, 5)]; R = dict(zip(jobs, ex.map(simulated, *zip(*jobs))))
    print("mapped area, 1e6 km2 (North America, Eurasia, Greenland, E Siberia)", {n: [round(float((m & REG[k]).sum() * C * C / 1e6), 2) for k in ("nam", "eas", "grl", "esi")] for n, m in O.items()})
    for n, m in O.items():
        for k in REG: G["d", n, k] = sdist(m & REG[k])
    for (k, t), h in R.items(): G["s", k, t] = np.maximum(sdist(h > 30), -900)
    # Greenland: today at 12 km, the cold outline, and the change to the Eemian minimum in the 15 runs
    b, s = (np.asarray(np.load(f"raw/work/{f}.npy", mmap_mode="r")[::1]) for f in ("bed30", "surf60")); pick = lambda a, n: a[np.clip(((90 - LA) * n).astype(int), 0, a.shape[0] - 1), ((LO + 180) * n).astype(int) % a.shape[1]] / 2.0
    G["b0"], t = pick(b, 120), 0; h0 = np.maximum(pick(s, 60) - G["b0"], 0) * GRL; big = gaussian_filter((h0 > 50).astype(float), 1) > .5; G["d0"] = sdist(big); G["h0"] = gaussian_filter(h0, 1) * big; G["vg0"] = float(G["h0"].sum()) * AREA * M_ICE
    G["dGc"] = sdist(O["MIS5b_best_estimate"] & GRL); G["near"] = near(GRL, 60); q = [nc.Dataset(f"raw/old/gris/min{r}.nc") for r in RUNS] + [nc.Dataset("raw/old/gris/today.nc")]
    H = [map_coordinates(np.ma.filled(d["h_ice"][1100:], 0).astype(float), [(LA + 90) * 8 - .5 - 1100, (LO + 180) * 8 - .5], order=1, mode="nearest") * GRL for d in q]; share = np.mean([h > 100 for h in H[:-1]], 0)
    G["dEem"] = gaussian_filter(np.minimum(sdist(gaussian_filter(share, 1) > .5) - sdist(H[-1] > 100), 0), 2); G["hEem"] = gaussian_filter(np.mean(H[:-1], 0) - H[-1], 2); print("Greenland: today", round(float(big.sum() * C * C / 1e6), 2), "Eemian", round(float(((G["d0"] + G["dEem"]) > 0).sum() * C * C / 1e6), 2), "1e6 km2")
    G["seam"] = near(NAM, 40) & near(GRL, 40); G["any"] = NAM | GRL | EAS | ESI | G["near"]; G["eas"] = 1.15
    with ProcessPoolExecutor(9, mp_context=get_context("fork")) as ex: R = list(ex.map(step, TIMES))
    print(" ka    sea   North America  Eurasia  Greenland  Antarctica (m of sea level) | wanted for the north, factor")
    for t, r in zip(TIMES, R): print(f"{t:4} {sea(t):6.1f} {r[3][0]:8.1f} {r[3][1]:9.1f} {r[3][2]:9.1f} {ant(t):9.1f}   | {float(np.mean(r[4])) if t > 21 else 0:6.1f} {r[2]:.2f}")

    # ---- the ground ----
    small = lambda a: a.reshape(NW // 4, 4, NW // 4, 4).mean((1, 3)); L = np.array([small(r[1]) for r in R]); YL = np.array([small(from_deg(np.maximum(v[1], 0), LO, LA)) for v in G["V"]]); TA = np.array(TIMES, float)
    marine = small(np.maximum(-G["b0"], 0)); less = lambda h: np.maximum(h - np.minimum(marine * 1.13, h) * .9, 0)      # where the ice replaced sea only its excess weighs
    def load(t):
        if t >= 21: j = min(int(np.searchsorted(-TA, -t, side="right")) - 1, len(TA) - 2); w = (TA[j] - t) / (TA[j] - TA[j + 1]); return less(L[j] * (1 - w) + L[j + 1] * w)
        j = min(int((21 - t) * 2), 41); w = (21 - t) * 2 - j; return less(YL[j] * (1 - w) + YL[j + 1] * w)
    global TAU; best = None; lo4, la4 = (small(a) for a in (X, Y)); lo4, la4 = MG.unlaea(lo4, la4, 0); test = (la4 > 40)
    rsl = np.array([q["rsl"] for q in META["series"]]); T7 = {t: from_deg(G["V"][int((21 - t) * 2), 0] + rsl[int((21 - t) * 2)], lo4, la4) for t in (21, 18, 15, 12, 9, 6)}
    for tau in (1.5, 2.5, 4.0):
        TAU = tau; w = bed_response(load); a = np.concatenate([-(w[float(t)] - w[0.0])[test] for t in T7]); y = np.concatenate([q[test] for q in T7.values()]); al = float((a * y).sum() / (a * a).sum()); e = float(np.sqrt(np.mean((y - al * a) ** 2)))
        print(f"ground, fitted to ICE-7G: relaxation {tau} kyr, factor {al:.2f}, misfit {e:.0f} m of {float(np.sqrt(np.mean(y ** 2))):.0f} m, correlation {np.corrcoef(a, y)[0, 1]:.2f}")
        if best is None or e < best[0]: best = (e, tau, al, w)
    _, TAU, al, w = best; inx = [(NW * C / 2 - (lambda q: q)(to_xy(GLO, GLA)[1])) / 48 - .5, (to_xy(GLO, GLA)[0] + NW * C / 2) / 48 - .5]; fade = smooth(20, 35, GLA)
    north = lambda t: -al * map_coordinates(w[float(t)] - w[0.0], inx, order=1, mode="nearest") * fade; rest = G["V"][0, 0] - (north(21) - SL21)       # what ICE-7G has beyond this at 21 ka: water load, bulges, the uneven sea

    # ---- Antarctica ----
    q = SO.today(); S = dict(zip(("b", "t", "ice", "fl", "gr"), q)); S["d0"] = SO.sdist(S["gr"]); n = len(GT) - 1; P = lambda a: map_coordinates(a.astype(float), [(2800 - SO.Y) / 40, (SO.X + 2800) / 40], order=1, mode="nearest"); h, bb, sl = (np.array(_g[k][n], float) for k in ("h", "hb", "sealev"))
    S["dm0"] = SO.sdist(P(np.where((np.array(_g["maskwater"][n]) < .5) & ((h > 10) | (bb > 0)), 1.0, 0.0)) > .5); S["h0"], S["b0"] = P(h), P(bb); z = np.load("raw/work/south.npz"); S["g21"], S["Z21"] = z["gl"][0], z["h"][0].astype(float) - 200
    u = z["gl"][0].astype(float) - 128; u = np.where(u > 90, 90 + (u - 90) * 8, u); S["D21"] = np.repeat(np.repeat(u, 2, 0), 2, 1); G["S"] = S
    SA = [191, 180, 170, 160, 150, 140, 136, 134, 133, 132, 131, 130, 129, 128, 127, 126, 125, 122, 120, 118, 115, 112, 110, 105, 100, 90, 80, 70, 60, 50, 40, 30, 25, 21]
    with ProcessPoolExecutor(8, mp_context=get_context("fork")) as ex: A = list(ex.map(antarctica, SA))
    print("Antarctica: ka, m of sea level against today, grounded within today's ice | today's grounded ice afloat, gone (1e6 km2)"); [print("  ", r[3]) for r in A]
    gl = np.stack([r[0] for r in A] + [z["gl"][21]]); c1 = sheet("data/old_southgl.webp", gl, 4); Hs = np.stack([r[1] for r in A] + [z["h"][21]]); nz = len(Hs); rows = -(-nz // 6); im = np.zeros((rows * 380, 6 * 380, 3), np.uint8)
    for k in range(nz): im[k // 6 * 380:(k // 6 + 1) * 380, k % 6 * 380:(k % 6 + 1) * 380, :2] = np.stack([Hs[k] >> 8, Hs[k] & 255], -1)
    Image.fromarray(im).save("data/old_souths.webp", lossless=True, quality=90, method=5, exact=True); south = dict(ages=SA, layers=len(gl), cols=c1[0], rows=c1[1], hcols=6, hrows=rows)

    # ---- 1 degree fields ----
    out, cf = [], lambda a: spline_filter1d(spline_filter1d(a, 3, axis=1, mode="grid-wrap"), 3, axis=0, mode="mirror"); box = (GLA > 36); wn = from_work(gaussian_filter(G["any"].astype(float), 3), GLO, GLA) * smooth(36, 40, GLA)
    sa = np.array(SA, float); bedS = np.array([r[2] for r in A]); ws = smooth(-52, -60, GLA[145:])
    for t, (D, H, *_) in zip(TIMES, R):
        if t == 21: out.append(V[0]); continue
        Vy = G["V"][twin(t)]; o = np.arange(-1, 2) / 3; lo3, la3 = np.meshgrid((lon[:, None] + o).ravel(), (lat[:, None] + o).ravel()); m3 = lambda a: from_work(a, lo3, la3).reshape(180, 3, 360, 3).mean((1, 3)); h, d = (m3(a) for a in (H, np.clip(D, -400, 400)))
        h = np.where(box, Vy[1] * (1 - wn) + h * wn, Vy[1]); d = np.where(box, Vy[2] * (1 - wn) + d * wn, Vy[2]); f = cold(t); dB = north(t) - sea(t) + rest * f
        j = min(int(np.searchsorted(-sa, -t, side="right")) - 1, len(sa) - 2); k = (sa[j] - t) / (sa[j] - sa[j + 1]); r21 = V[0, 0][145:] - (bedS[-1] - SL21); dB[145:] = dB[145:] * (1 - ws) + (bedS[j] * (1 - k) + bedS[j + 1] * k - sea(t) + r21 * (1 - float(smooth(21, 30, t)))) * ws
        out.append(np.array([cf(dB), cf(h), cf(np.clip(d, -400, 400))]))
    out.append(V[42]); A7 = np.array(out); F = [dict(name=n, off=float(np.floor(A7[:, k].min())), step=q) for k, (n, q) in enumerate((("dB", .05), ("H", .25), ("M", .05)))]; nl, cols = len(A7), 9; rows = -(-nl // cols); im = np.zeros((rows * 180, 3 * cols * 360, 3), np.uint8)
    for k, q in enumerate(F):
        v = np.round((A7[:, k] - q["off"]) / q["step"]); print(q["name"], "range", A7[:, k].min(), A7[:, k].max()); assert v.min() >= 0 and v.max() < 65536; v = v.astype(np.uint16)
        for i in range(nl): y, x = i // cols * 180, k * cols * 360 + i % cols * 360; im[y:y + 180, x:x + 360, 0] = v[i] >> 8; im[y:y + 180, x:x + 360, 1] = v[i] & 255
    young = np.asarray(Image.open("data/coarse.webp").convert("RGB")); im[:180, :360, 2] = young[:180, :360, 2]; im[:180, cols * 360:cols * 360 + 360, 2] = young[:180, 7 * 360:8 * 360, 2]      # today's bare ground
    Image.fromarray(im).save("data/old_coarse.webp", lossless=True, quality=100, method=5, exact=True); print("old_coarse.webp", os.path.getsize("data/old_coarse.webp") // 1000, "kB"); np.save("raw/work/old_values.npy", A7.astype(np.float32))

    # ---- edge maps, 12 km ----
    margins = {}
    for k, (l0, x0, y1, wd, hg) in grids().items():
        nx, ny = int(wd / 12), int(hg / 12); x, y = np.meshgrid(x0 + (np.arange(nx) + .5) * 12, y1 - (np.arange(ny) + .5) * 12); lo, la = MG.unlaea(x, y, l0); e = np.minimum(np.minimum(x - x0, x0 + wd - x), np.minimum(y - y1 + hg, y1 - y)); W = smooth(0, 90, e) * smooth(38, 40, la) * from_work(gaussian_filter(G["any"].astype(float), 4), lo, la)
        if k == "eu": W *= from_work(gaussian_filter((~NAM & ~GRL & ~ESI).astype(float), 3), lo, la)
        else: W *= from_work(gaussian_filter((NAM | GRL | ESI | G["near"]).astype(float), 3), lo, la)
        E = np.stack([code(from_work(np.clip(r[0], -1000, 1000), lo, la)) for r in R] + [np.round(255 * W).astype(np.uint8)]); c, r_ = sheet(f"data/old_{k}.webp", E, 5); margins[k] = dict(lon0=l0, x0=x0, y1=y1, w=wd, h=hg, cols=c, rows=r_, layers=len(E), ages=TIMES)

    # ---- the Alps, 4 km ----
    import alps as AL
    D = nc.Dataset(AL.SRC); age = np.asarray(D["age"][:]); a = META["alps"]; nx, ny = a["nx"], a["ny"]; gx, gy = np.meshgrid(a["west"] + (np.arange(nx) + .5) * AL.DX, a["north"] - (np.arange(ny) + .5) * AL.DY); u, v = AL.utm32(gx, gy); xi, yi = (u - float(D["x"][0])) / 1000, (v - float(D["y"][0])) / 1000
    S1 = np.array([sea(q) for q in range(21, 116)]); src = [t if t <= 119 else (int(21 + np.argmin(np.abs(S1 - sea(t)))) if sea(t) < -8 else 118) for t in TIMES]; print("Alps, stand-ins", {t: s for t, s in zip(TIMES, src) if t != s}); get = lambda s: np.ma.filled(D["thk"][int(np.argmin(np.abs(age - s)))], 0).astype(np.float32)
    P = [AL.frame((get(s), xi, yi)) for s in src]; lo_ = np.asarray(Image.open("data/alps_lo.webp").convert("RGB")); hh, ww = ny // 4, nx // 4; cols = 11; rows = -(-(len(P) + 1) // cols); im = np.zeros((rows * hh, cols * ww, 3), np.uint8)
    for k, (T, d) in enumerate(P): T, d = (q.reshape(hh, 4, ww, 4).mean((1, 3)) for q in (T, d)); T = np.round(T).astype(int); im[k // cols * hh:(k // cols + 1) * hh, k % cols * ww:(k % cols + 1) * ww] = np.stack([T >> 8, T & 255, np.clip(np.round(128 + 8 * d), 0, 255)], -1)
    k = len(P); im[k // cols * hh:(k // cols + 1) * hh, k % cols * ww:(k % cols + 1) * ww] = lo_[21 // 5 * hh:(21 // 5 + 1) * hh, 21 % 5 * ww:(21 % 5 + 1) * ww]; j = TIMES.index(21); im[j // cols * hh:(j // cols + 1) * hh, j % cols * ww:(j % cols + 1) * ww] = lo_[:hh, :ww]
    Image.fromarray(im).save("data/old_alps.webp", lossless=True, quality=80, method=5, exact=True); print("old_alps.webp", os.path.getsize("data/old_alps.webp") // 1000, "kB")

    ice0, series = META["series"][-1]["ice"], []
    for t, r in zip(TIMES, R): s = sea(t); series.append(dict(ka=t, sea=round(s, 1), sd=round(sea_sd(t), 1), ice=round(ice0 - .3945 * (s if s < 0 else -gre(t) - ant(t)), 2), ant=round(ant(t), 1), green=round(gre(t), 1), north=[round(q, 1) for q in r[3][:2]]))
    fine = [[t, round(sea(t), 1)] for t in range(191, 20, -1)]; series[-1]["ice"] = META["series"][0]["ice"]; m = json.load(open("data/meta.json")); o = m.get("old", {})
    o.update(fields=F, times=TIMES + [0], cols=9, rows=-(-nl // 9), series=series, sea=fine, margins=margins, south=south, alps=dict(cols=11, rows=rows, src=src), stamp=int(time.time())); m["old"] = o; json.dump(m, open("data/meta.json", "w")); np.savez_compressed("raw/work/old_edge.npz", **{str(t): code(r[0]) for t, r in zip(TIMES, R)}); print(round(time.time() - t0, 1), "s")


if __name__ == "__main__": main()
