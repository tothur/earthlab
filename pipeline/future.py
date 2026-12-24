"""The seven CMIP7 ScenarioMIP pathways to 2300 -> data/future.json, data/f_{pathway}.webp.

Amounts come from CMIP7, shapes from older ice-sheet runs, because no CMIP7 maps of the ice exist yet:
  warming    MAGICC 7.6 (Zenodo 23875147), 600 runs a pathway, against each run's own 1850-1900
  sea level  SLEIP phase 1 (Zenodo 25379256), thirteen emulators driven by that warming (ten after 2100), against 1995-2014.  Middle: the mean of the emulators' medians; range: lowest
             17th to highest 83rd percentile, both as in the SLEIP paper
  Antarctica ISMIP6-2300 (Zenodo 24238754): change of thickness every 50 years, median and spread of the runs (about 40 km).  Cooler pathways use the runs with SSP1-2.6, Medium
             those whose climate stops changing in 2100, High those with SSP5-8.5; each map is median - k * spread with k chosen so that the ice lost above flotation is what
             SLEIP gives for that pathway and year
             An ice shelf that keeps less than half of its ice is taken away whole, one that keeps more stays whole: shelves do not survive in scraps
  Greenland  a series of ever smaller ice sheets: GrISLENS 2018-2203, then further along the way PISM's two warm end states (year 3007, RCP2.6 and RCP4.5) differ, which
             leaves out that model's misfit to today's ice; each map is the stage whose loss is SLEIP's
  measured   HadCRUT5 yearly means to 2025
f_*.webp: left Greenland, right Antarctica, six rows (2050 ... 2300); R,G = metres of ice lost + 200, 380 x 380 cells: 16 km in Antarctica, 7.4 km in Greenland.
usage: python pipeline/future.py"""
import csv, gzip, json, os, sys, time
import numpy as np, netCDF4 as nc
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from scipy.interpolate import griddata
from scipy.ndimage import map_coordinates, gaussian_filter, label, binary_dilation
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import south
KEYS = {"H": ("High", "SSP3 - High Emissions", "high"), "HL": ("High to Low", "SSP5 - Medium-Low Emissions_a", "low"), "M": ("Medium", "SSP2 - Medium Emissions", "high_repeat"), "ML": ("Medium-Low", "SSP2 - Medium-Low Emissions", "low"),
        "L": ("Low", "SSP2 - Low Emissions", "low"), "VL": ("Very Low", "SSP1 - Very Low Emissions", "low"), "LN": ("Low to Negative", "SSP2 - Low Overshoot_a", "low")}
YRS = [2050, 2100, 2150, 2200, 2250, 2300]; AX = list(range(2000, 2301, 5)); N = 380; SEA = 3.618e8; R = 6371.0; RHO = 1028 / 910.0
say = lambda *a: print(*a, flush=True)


def yearly(v):
    """Some emulators give every tenth year only: fill in between, so that every year has the same emulators.  Three end in 2100 and drop out there."""
    i = np.where(np.isfinite(v))[0]; k = np.arange(len(v)); return np.where(k > i[-1], np.nan, np.interp(k, i, v[i])) if len(i) else v


def series():
    r = csv.reader(gzip.open("raw/magicc/gsat.csv.gz", "rt")); h = next(r); y = [int(q) for q in h[7:]]; T = {}
    for q in r: T.setdefault(q[2], []).append(np.array(q[7:], float))
    r = csv.reader(open("raw/sleip/cmip7.csv")); h = next(r); ys = [int(q[:4]) for q in h[6:]]; Q = {}
    for q in r: Q.setdefault((q[3], q[5], round(float(q[1]))), []).append(yearly(np.array([float(v) if v else np.nan for v in q[6:]])))
    o = {}; pick = [ys.index(q) for q in AX]
    for k, (name, long, _) in KEYS.items():
        a = np.array(T[long]); a -= a[:, y.index(1850):y.index(1900) + 1].mean(1)[:, None]; b = a[:, [y.index(q) for q in AX]]; o[k] = {"name": name, "t": [np.percentile(b, p, 0) for p in (50, 17, 83)], "tpeak": float(np.median(a[:, :y.index(2300) + 1].max(1)))}
        for v, s in (("total", "sea"), ("GIS", "gis"), ("AIS", "ais"), ("glaciers", "gl"), ("thermosteric", "th"), ("landwater", "lw")):
            m = np.array(Q[k, v, 50])[:, pick]; o[k][s] = [np.nanmean(m, 0), np.nanmin(np.array(Q[k, v, 17])[:, pick], 0), np.nanmax(np.array(Q[k, v, 83])[:, pick], 0)]
    return o


def etopo(lo, la, d=0.0):
    h = south.np.load("raw/work/bed30.npy", mmap_mode="r"); s = np.load("raw/work/surf60.npy", mmap_mode="r"); f = lambda a, n: np.array(a[np.clip(((90 - la) * n).astype(int), 0, a.shape[0] - 1), ((lo + 180) * n).astype(int) % a.shape[1]]) / 2.0
    b, z = f(h, 120), f(s, 60); t = z - b; return b, np.where((t > 5) & (z > 1), np.minimum(t, np.maximum(z, 1) * 9.3), 0)


def afloat(b, h): return np.maximum(h - np.maximum(-b, 0) * RHO, 0)      # thickness above flotation


def antarctica(S):
    g = -south.L + (np.arange(N) + .5) * 2 * south.L / N; X, Y = np.meshgrid(g, g[::-1]); d = nc.Dataset("raw/ais2300/thick.nc")
    gl = np.degrees(np.arcsin(np.polynomial.legendre.leggauss(513)[0]))[:85]; b, H, ice, fl, _ = south.today(); lo4, la4 = south.lonlat(south.X, south.Y); lo, la = south.lonlat(X, Y)
    def field(k, lo, la): return map_coordinates(np.ma.filled(d[k][:], 0).reshape(85, 1026)[::-1], [np.interp(la, gl, np.arange(85)), (lo + 180) / 360 * 1025], order=1, mode="nearest")
    f = np.radians(-la4); k0 = np.hypot(south.X, south.Y) * np.sqrt(1 - (south.E2 * np.sin(f)) ** 2) / (6378.137 * np.maximum(np.cos(f), 1e-6)); area = (south.C / k0) ** 2; a0 = afloat(b, H)
    loss = lambda D: float(((a0 - afloat(b, np.maximum(H + D, 0) * (H > 0))) * area).sum() * 910 / 1028 / SEA); out, tab = {}, {}
    say("Antarctica today", round(float((a0 * area).sum() * 910 / 1028 / SEA), 1), "m above flotation")
    for p in {v[2] for v in KEYS.values()}:
        F = {y: [field(f"{p}_{q}_{y}", lo4, la4) for q in ("median", "std")] for y in YRS}; say(p, "loss of the median map", [round(loss(F[y][0]), 2) for y in YRS], "median - 1 spread", [round(loss(F[y][0] - F[y][1]), 2) for y in YRS])
        for s in [s for s in KEYS if KEYS[s][2] == p]:
            m = []; row = []
            for y in YRS:
                want = float(np.interp(y, AX, S[s]["ais"][0]) - np.interp(2015, AX, S[s]["ais"][0])); a, z = -3.0, 3.0
                for _ in range(24):
                    k = (a + z) / 2; a, z = (k, z) if loss(F[y][0] - k * F[y][1]) < want else (a, k)
                M, D = field(f"{p}_median_{y}", lo, la), field(f"{p}_std_{y}", lo, la); m.append(-(M - k * D)); row.append((round(want, 3), round(k, 2), round(loss(F[y][0] - k * F[y][1]), 3)))
            out[s] = shelves(m, s); tab[s] = row; say(" ", s, "(asked m, k, got m)", row)
    return out, tab


def shelves(m, s):
    g = -south.L + (np.arange(N) + .5) * 2 * south.L / N; X, Y = np.meshgrid(g, g[::-1]); b, H = etopo(*south.lonlat(X, Y)); fl = (H > 0) & (b < 0) & (H * 910 / 1028 < -b + 5); lab, n = label(fl); o = []; note = []
    for y, L in zip(YRS, m):
        L = L.copy(); new = (H - L > 0) & (b < 0) & ((H - L) * 910 / 1028 < -b)
        for i in range(1, n + 1):
            r = lab == i
            if r.sum() < 7: continue                                # under some 1,700 km2: as the maps have it
            left = np.maximum(H - L, 0)[r].sum() / H[r].sum()
            if left < 0.5: L[r] = H[r] + 500; k = binary_dilation(r, iterations=2) & ~r & (new | (H == 0)); L[k] = np.maximum(L[k], H[k] + 300); note.append((y, int(r.sum() * (2 * south.L / N) ** 2 / 1e3), round(float(left), 2)))
            else: q = np.minimum(gaussian_filter(np.where(r, L / np.maximum(H, 1), 0), 3) / np.maximum(gaussian_filter(r.astype(float), 3), 1e-3), 0.8); L[r] = (q * H)[r]
        o.append(L)
    say("   shelves gone (year, 1000 km2, share left)", [q for q in note if q[1] > 20]); return o


def greenland(S):
    W = 2816.0; x0, y1 = -W / 2, -624.0; g = (np.arange(N) + .5) * W / N; X, Y = np.meshgrid(x0 + g, y1 - g); r = np.hypot(X, Y); la = 90 - 2 * np.degrees(np.arcsin(r / 2 / R)); lo = np.degrees(np.arctan2(X, -Y)) - 45
    b, H = etopo(lo, la); f = np.radians(la); q = lambda p: np.tan(np.pi / 4 - p / 2) / ((1 - south.E2 * np.sin(p)) / (1 + south.E2 * np.sin(p))) ** (south.E2 / 2); m70 = np.cos(np.radians(70)) / np.sqrt(1 - (south.E2 * np.sin(np.radians(70))) ** 2)
    rp = 6378137.0 * m70 * q(f) / q(np.radians(70)); a = np.radians(lo + 45); px, py = rp * np.sin(a), -rp * np.cos(a); G = np.load("raw/gris/gl.npz"); near = (np.abs(px) < 1.1e6) & (py > -3.45e6) & (py < -5.5e5)
    pt = np.stack([G["x"], G["y"]], 1); on = lambda h, m: np.where(m < 0, h, 0)
    def mesh(v): o = np.zeros(px.shape); o[near] = griddata(pt, v, (px[near], py[near]), method="linear", fill_value=0); return o
    P = {k: np.load(f"raw/gris/pism{k}.npz") for k in ("26", "45")}; p0 = P["26"]; pick = lambda h: map_coordinates(h, [(py - p0["y"][0]) / 1800, (px - p0["x"][0]) / 1800], order=1, mode="constant", cval=0)
    h0 = on(G["h"][0], G["m"][0])
    with ThreadPoolExecutor(5) as ex: D = list(ex.map(lambda i: mesh(on(G["h"][i], G["m"][i]) - h0), range(5)))
    main = pick((p0["thk"] > 0).astype(float)) * 0 + (mesh(h0) > 10); main = gaussian_filter(main.astype(float), 1) > 0.05      # the ice sheet itself, without the free-standing ice caps
    D.append(D[-1] + np.where(main, np.minimum(gaussian_filter(pick(P["45"]["thk"].astype(float)) - pick(P["26"]["thk"].astype(float)), 1), 0), 0))
    a0 = afloat(b, H); cell = (W / N) ** 2; loss = lambda d: float(((a0 - afloat(b, np.maximum(H + d, 0) * (H > 0))) * cell * main).sum() * 910 / 1028 / SEA); L = [loss(d) for d in D]
    say("Greenland today", round(float((a0 * cell * main).sum() * 910 / 1028 / SEA), 2), "m; stages lose", [round(v, 3) for v in L], "area left, M km2", [round(float((((H + d) > 10) & (H > 10) & main).sum() * cell / 1e6), 3) for d in D])
    out = {}
    for s in KEYS:
        m = []; row = []
        for y in YRS:
            want = float(np.interp(y, AX, S[s]["gis"][0]) - np.interp(2018, AX, S[s]["gis"][0])); i = int(np.clip(np.searchsorted(L, want) - 1, 0, len(L) - 2)); lo_, hi_ = 0.0, 1.0
            for _ in range(20): w = (lo_ + hi_) / 2; lo_, hi_ = (w, hi_) if loss(D[i] * (1 - w) + D[i + 1] * w) < want else (lo_, w)
            d = D[i] * (1 - w) + D[i + 1] * w; m.append(-d); row.append((round(want, 3), i, round(w, 2), round(loss(d), 3)))
        out[s] = m; say(" ", s, "(asked m, stage, share, got m)", row)
    return out, dict(x0=x0, y1=y1, w=W, lon0=-45), D


if __name__ == "__main__":
    S = series()
    for k, s in S.items(): say(k, "warming 2100 %.2f 2300 %.2f peak %.2f | sea 2100 %.2f (%.2f-%.2f) 2300 %.2f (%.2f-%.2f)" % (s["t"][0][20], s["t"][0][-1], s["tpeak"], *[s["sea"][i][20] for i in range(3)], *[s["sea"][i][-1] for i in range(3)]))
    A, tab = antarctica(S); G, box, D = greenland(S); os.makedirs("raw/work", exist_ok=True); np.savez_compressed("raw/work/future.npz", stages=np.array(D, "f4"), **{f"a_{k}": np.array(v, "f4") for k, v in A.items()}, **{f"g_{k}": np.array(v, "f4") for k, v in G.items()})
    def sheet(s):
        q = np.vstack([np.hstack([G[s][i], A[s][i]]) for i in range(6)]); v = (np.round(q / 2) * 2 + 200).clip(0, 8191).astype(int); f = f"data/f_{s}.webp"
        Image.fromarray(np.stack([v >> 8, v & 255, v * 0], -1).astype(np.uint8)).save(f, lossless=True, quality=80, method=5); return s, os.path.getsize(f) >> 10
    with ThreadPoolExecutor(7) as ex: say("KB", list(ex.map(sheet, KEYS)))
    r = list(csv.reader(open("raw/hadcrut/annual.csv")))[1:]; r = [q for q in r if int(q[0]) < 2026]; y = [int(q[0]) for q in r]; v = np.array([float(q[1]) for q in r]); v -= v[y.index(1850):y.index(1900) + 1].mean(); say("measured", y[-1], [round(float(q), 2) for q in v[-4:]], "ten years", round(float(v[-10:].mean()), 2))
    rd = lambda a, n: [round(float(q), n) for q in a]
    json.dump({"stamp": int(time.time()), "years": AX, "steps": [2026] + YRS, "n": N, "green": box, "off": 200, "seen": {"from": y[0], "t": rd(v, 2)}, "paths": {k: {"name": s["name"], "peak": round(s["tpeak"], 2), **{q: [rd(a, 3 if q != "t" else 2) for a in s[q]] for q in ("t", "sea", "gis", "ais", "gl", "th", "lw")}} for k, s in S.items()}}, open("data/future.json", "w"), separators=(",", ":"))
    say("future.json", os.path.getsize("data/future.json") >> 10, "KB")
