"""The Alpine icefield (Seguinot et al. 2018, PISM, 1 km, EPICA forcing with less snowfall in cold times), 21,000 years ago to
today in steps of 1000 years -> data/alps.webp and data/alps_lo.webp, meta.alps.

One lossless picture, a panel per step (oldest first).  R,G: ice thickness, m.  B: signed distance to the ice edge,
128 + 8 km (inside positive), so that the edge moves rather than fades between two steps.  Ice counts from 10 m thick.
usage: python pipeline/alps.py
"""
import json, os, time
import netCDF4 as nc
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
from scipy.ndimage import distance_transform_edt, map_coordinates, zoom

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC, COLS, DX, DY = "raw/alps/alpcyc.1km.epic.pp.ex.1ka.nc", 5, 1 / 80, 1 / 110
AGES = list(range(21, -1, -1))


def utm32(lon, lat):
    """WGS 84 / UTM zone 32N (Snyder's series; good to a metre here)."""
    a, f = 6378137.0, 1 / 298.257223563; e = f * (2 - f); q = e / (1 - e); p = np.radians(lat); s, c, t = np.sin(p), np.cos(p), np.tan(p) ** 2
    n = a / np.sqrt(1 - e * s * s); C = q * c * c; A = np.radians(lon - 9) * c
    M = a * ((1 - e / 4 - 3 * e ** 2 / 64 - 5 * e ** 3 / 256) * p - (3 * e / 8 + 3 * e ** 2 / 32 + 45 * e ** 3 / 1024) * np.sin(2 * p) + (15 * e ** 2 / 256 + 45 * e ** 3 / 1024) * np.sin(4 * p) - 35 * e ** 3 / 3072 * np.sin(6 * p))
    x = 0.9996 * n * (A + (1 - t + C) * A ** 3 / 6 + (5 - 18 * t + t * t + 72 * C - 58 * q) * A ** 5 / 120) + 5e5
    return x, 0.9996 * (M + n * np.tan(p) * (A * A / 2 + (5 - t + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * t + t * t + 600 * C - 330 * q) * A ** 6 / 720))


def frame(job):
    h, xi, yi = job; fine = zoom(h, 2, order=1, grid_mode=True, mode="nearest"); i = fine > 10          # the edge at 500 m, from the thickness between cells
    d = (distance_transform_edt(i) - distance_transform_edt(~i)) / 2 if i.any() else np.full(fine.shape, -99.0)
    d = d.reshape(h.shape[0], 2, h.shape[1], 2).mean((1, 3))
    at = lambda q, out: map_coordinates(q, [yi, xi], order=1, mode="constant", cval=out)
    return at(h, 0.0), np.clip(at(d, -99.0), -16, 15.875)


if __name__ == "__main__":
    t0 = time.time(); D = nc.Dataset(SRC); age = np.asarray(D["age"][:]); pick = [int(np.argmin(abs(age - a))) for a in AGES]; assert np.allclose(age[pick], AGES)
    x, y = np.asarray(D["x"][:]), np.asarray(D["y"][:]); H = np.ma.filled(D["thk"][pick[0]:pick[-1] + 1], 0).astype(np.float32)
    LO, LA = np.asarray(D["lon"][:], float), np.asarray(D["lat"][:], float); X, Y = np.meshgrid(x, y); u, v = utm32(LO, LA)
    print("projection error, m:", round(float(np.hypot(u - X, v - Y).max()), 1)); any_ = (H > 10).any(0)
    n4 = lambda q, s: (np.floor if s < 0 else np.ceil)(q * 20) / 20
    w, e, s, n = n4(LO[any_].min() - .2, -1), n4(LO[any_].max() + .2, 1), n4(LA[any_].min() - .15, -1), n4(LA[any_].max() + .15, 1)
    nx, ny = (int(round(q / 4)) * 4 for q in ((e - w) / DX, (n - s) / DY)); e, s = w + nx * DX, n - ny * DY
    gx, gy = np.meshgrid(w + (np.arange(nx) + .5) * DX, n - (np.arange(ny) + .5) * DY); u, v = utm32(gx, gy); xi, yi = (u - x[0]) / 1000, (v - y[0]) / 1000
    with ProcessPoolExecutor(11) as p: F = list(p.map(frame, [(h, xi, yi) for h in H]))
    rows = -(-len(F) // COLS)
    def write(path, F, q):
        a, b = ny // q, nx // q; im = np.zeros((rows * a, COLS * b, 3), np.uint8); im[..., 2] = 0
        for k, (T, d) in enumerate(F):
            T, d = (g.reshape(a, q, b, q).mean((1, 3)) for g in (T, d)); T = np.round(T).astype(int); sl = np.s_[k // COLS * a:(k // COLS + 1) * a, k % COLS * b:(k % COLS + 1) * b]
            im[sl] = np.stack([T >> 8, T & 255, np.clip(np.round(128 + 8 * d), 0, 255)], -1)
        Image.fromarray(im).save(path, lossless=True, quality=80, method=5, exact=True); print(path, im.shape, round(os.path.getsize(path) / 1e6, 2), "MB")
    write("data/alps.webp", F, 1); write("data/alps_lo.webp", F, 4)
    vol = [round(float(h.sum() / 1e6), 1) for h in H]; area = [round(float((h > 10).sum() / 1e3), 1) for h in H]
    m = json.load(open("data/meta.json")); m["alps"] = dict(west=w, north=n, east=e, south=s, nx=nx, ny=ny, cols=COLS, rows=rows, ages=AGES, volume=vol, area=area); m["tiles"]["stamp"] = int(time.time()); json.dump(m, open("data/meta.json", "w"))
    print({k: v for k, v in m["alps"].items() if k not in ("ages",)})
    # against the mapped edge (GLACIMONTIS), over the box where the model has ice
    try:
        g = np.load("raw/work/glaciers30.npy", mmap_mode="r"); la = n - (np.arange(ny) + .5) * DY; lo = w + (np.arange(nx) + .5) * DX
        M = g[np.ix_(((90 - la) * 120).astype(int), ((lo + 180) * 120).astype(int))] > 127; W = np.cos(np.radians(la))[:, None] * DX * DY * 111.195 ** 2
        box = (gx > 5) & (gx < 16) & (gy > 44) & (gy < 48.4); f = lambda q: float(((q & box) * W).sum()) / 1e3; print("mapped, 1e3 km2", round(f(M), 1))
        for k in range(8):
            I = F[k][1] > 0; print(AGES[k], "ka: modelled", round(f(I), 1), "overlap", round(f(I & M), 1), "only modelled", round(f(I & ~M), 1), "only mapped", round(f(M & ~I), 1), "agreement", round(f(I & M) / f(I | M), 2))
    except FileNotFoundError: pass
    print(round(time.time() - t0, 1), "s")
