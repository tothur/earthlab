"""Mapped ice sheet edges through time -> data/edge_na.webp, data/edge_eu.webp (6 km) and *_lo.webp (12 km), meta.margins.

  na  North America: NADI-1, optimal extents (Dalton et al. 2023), every 500 years, 21 to 1 ka
  eu  Eurasia: DATED-1, most credible extents (Hughes et al. 2016), every 1000 years, 21 to 10 ka, then none at 9 ka
Each is a stack of layers on an equal-area grid around the pole (sphere, central meridian lon0): signed distance to the edge,
128 + km, inside positive; from 90 km inwards a step is 8 km, so that an edge which draws back by hundreds of km between two
maps still moves (with a plain cut-off both maps would cancel out over a wide strip).  The last layer is where the map counts (0..255): outside, ICE-7G's own edge does, and it is merged
into the layers there so that the two join.  Three layers to a picture panel (R, G, B).
usage: python pipeline/margins.py
"""
import json, os, sys, time
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shp

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RE, CELL, SUB = 6371.0, 6.0, 3
SETS = {
    "na": dict(lon0=-95, x=(-3300, 3300), y=(-5520, 120), ages=[k / 2 for k in range(42, 1, -1)], file=lambda a: f"raw/nadi/shp/{a:g}ka_cal_OPTIMAL_NADI-1_Dalton_etal_QSR",
               # west of a line through Nares Strait, Baffin Bay and the Labrador Sea: the rest is Greenland's
               domain=[(-172, 30), (-172, 75), (-150, 86), (-62, 86), (-58, 83.4), (-61, 82), (-66, 80.8), (-72, 79), (-75, 77.5), (-74, 75.5), (-67, 73), (-61, 69), (-57, 65), (-53, 60), (-45, 55), (-40, 45), (-40, 30)]),
    "eu": dict(lon0=0, x=(-1200, 2700), y=(-4560, 240), ages=list(range(21, 9, -1)), file=lambda a: f"raw/dated/shp/{a}",
               domain=[(-13, 45), (-13, 62), (-5, 67), (0, 72), (0, 85), (60, 87), (118, 84), (118, 60), (100, 45)]),
}


def laea(lon, lat, lon0):
    r = 2 * RE * np.sin(np.radians(90 - lat) / 2); a = np.radians(lon - lon0); return r * np.sin(a), -r * np.cos(a)


def unlaea(x, y, lon0): return (np.degrees(np.arctan2(x, -y)) + lon0 + 540) % 360 - 180, 90 - 2 * np.degrees(np.arcsin(np.clip(np.hypot(x, y) / (2 * RE), 0, 1)))


def dated_ll(q):
    """North pole equal-area on the WGS 84 ellipsoid -> lon, lat."""
    a, f = 6378137.0, 1 / 298.257223563; e2 = f * (2 - f); e = e2 ** .5; qp = 1 + (1 - e2) / (2 * e) * np.log((1 + e) / (1 - e))
    b = np.arcsin(np.clip(1 - (q[:, 0] ** 2 + q[:, 1] ** 2) / (a * a * qp), -1, 1))
    lat = b + (e2 / 3 + 31 * e2 ** 2 / 180) * np.sin(2 * b) + 23 * e2 ** 2 / 360 * np.sin(4 * b); return np.degrees(np.arctan2(q[:, 0], -q[:, 1])), np.degrees(lat)


def draw(rings, S, nx, ny):
    im = Image.new("L", (nx * SUB, ny * SUB)); d = ImageDraw.Draw(im); k = SUB / CELL; todo = []
    for lon, lat in rings:
        x, y = laea(lon, lat, S["lon0"]); a = float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1])) / 2; todo.append((abs(a), a < 0, (x - S["x"][0]) * k - .5, (S["y"][1] - y) * k - .5))
    for _, solid, x, y in sorted(todo, key=lambda t: -t[0]): d.polygon(list(zip(x.tolist(), y.tolist())), fill=1 if solid else 0)
    return np.asarray(im).astype(bool)


def ice7g(age, lon, lat, V):
    """ICE-7G's signed distance to its edge, as the viewer interpolates it (B-spline coefficients, 1 degree)."""
    q = np.pad(V[int(round((21 - age) * 2)), 2], ((3, 3), (0, 0)), mode="edge"); q = np.pad(q, ((0, 0), (3, 3)), mode="wrap")
    return map_coordinates(q, [89.5 - lat + 3, lon + 179.5 + 3], order=3, prefilter=False, mode="nearest")


def layer(job):
    key, age = job; S = SETS[key]; nx, ny = (int(round((S[c][1] - S[c][0]) / CELL)) for c in "xy"); g = lambda n: (np.arange(n * SUB) + .5) * CELL / SUB
    lon, lat = unlaea(*np.meshgrid(S["x"][0] + g(nx), S["y"][1] - g(ny)), S["lon0"]); dom = draw([tuple(np.array(S["fine"]).T)], S, nx, ny) | draw([tuple(np.array(S["fine"][::-1]).T)], S, nx, ny)
    if age is None:
        w = gaussian_filter(dom.astype(np.float32), 20 * SUB / CELL).reshape(ny, SUB, nx, SUB).mean((1, 3)); return np.round(255 * w).astype(np.uint8), None
    f = S["file"](age)
    if key == "eu": f = next(os.path.join(r, f"TS{age}_mc") for r, _, fs in os.walk("raw/dated/shp") if f"TS{age}_mc.shp" in fs)
    rings = [r for s in shp.shapes(f + ".shp") for r in s]; m = draw([dated_ll(r) if key == "eu" else (r[:, 0], r[:, 1]) for r in rings], S, nx, ny)
    model = ice7g(age, lon, lat, np.load("raw/coarse_values.npy", mmap_mode="r")) > 0; a = (CELL / SUB) ** 2 / 1e6; both = m & model & dom
    stat = [age] + [round(float(q.sum() * a), 2) for q in (m & dom, model & dom, both)]
    m = m | (model & ~dom); d = (distance_transform_edt(m) - distance_transform_edt(~m)) * CELL / SUB if m.any() else np.full(m.shape, -127.0)
    d = d.reshape(ny, SUB, nx, SUB).mean((1, 3)); d = np.where(d > 90, 90 + (d - 90) / 8, d); return np.clip(np.round(128 + d), 1, 255).astype(np.uint8), stat


def write(path, A, cols=5):
    n, h, w = A.shape; p = -(-n // 3); rows = -(-p // cols); im = np.zeros((rows * h, cols * w, 3), np.uint8)
    for k in range(n): j = k // 3; im[j // cols * h:(j // cols + 1) * h, j % cols * w:(j % cols + 1) * w, k % 3] = A[k]
    Image.fromarray(im).save(path, lossless=True, quality=80, method=5, exact=True); print(path, im.shape, round(im.shape[0] * im.shape[1] / 1e6, 1), "Mpx", round(os.path.getsize(path) / 1e6, 2), "MB", flush=True); return cols, rows


def main():
    t0 = time.time(); M = {}
    for S in SETS.values():                                      # the domain's outline, with points every degree or so
        p = S["domain"] + S["domain"][:1]; S["fine"] = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(p, p[1:]) for t in np.linspace(0, 1, 40, endpoint=False)] + [p[0]]
    jobs = [(k, a) for k, S in SETS.items() for a in S["ages"] + [None]]
    from multiprocessing import get_context
    with ProcessPoolExecutor(10, mp_context=get_context("fork")) as ex: R = dict(zip(jobs, ex.map(layer, jobs)))
    for k, S in SETS.items():
        L = [R[k, a][0] for a in S["ages"]]; ages = list(S["ages"])
        if k == "eu": L.append(np.ones_like(L[0])); ages.append(9)
        A = np.stack(L + [R[k, None][0]]); n, h, w = A.shape; lo = np.round(A.reshape(n, h // 2, 2, w // 2, 2).mean((2, 4))).astype(np.uint8); cols, rows = write(f"data/edge_{k}.webp", A); write(f"data/edge_{k}_lo.webp", lo)
        M[k] = dict(lon0=S["lon0"], x0=S["x"][0], y1=S["y"][1], w=S["x"][1] - S["x"][0], h=S["y"][1] - S["y"][0], cols=cols, rows=rows, layers=n, ages=ages)
        print(k, "age, area 1e6 km2: mapped, ICE-7G, both"); print("\n".join(f"  {a:5g} {m:6.2f} {i:6.2f} {b:6.2f}   shared {b / max(m + i - b, 1e-9):.0%}" for a, m, i, b in (R[k, a][1] for a in S["ages"]) if a % 1 == 0))
    m = json.load(open("data/meta.json")); m["margins"] = M; m["tiles"]["stamp"] = int(time.time()); json.dump(m, open("data/meta.json", "w")); print(round(time.time() - t0, 1), "s")


if __name__ == "__main__": main()
