"""Antarctica through time -> data/south_gl.webp, data/south_s.webp, meta.south.  Polar stereographic plane (71 S, 0 up), steps of 1000 years, 21 to 0 ka.

  gl  signed distance to the grounding line (land and ice resting on the bed inside), 8 km cells, coded as in margins.py.  West Antarctica, the Peninsula,
      the Ross and Weddell Seas: the RAISED maps of 20, 15, 10 and 5 ka (raised.py) and today's line, distances interpolated in between.  Elsewhere: today's
      line moved by as much as it moves in PISM.
  s   height of the ice surface (or bare ground) over the sea of the time, 16 km cells, metres + 200.  PISM best-fit run (Albrecht et al. 2020): today's real
      surface plus the change of thickness in the model (corrected within some hundred km of the places where RAISED gives a measured one) and of the ground in ICE-7G; in front of today's ice the model's own surface, held between just resting
      on the bed and the steepest profile stiff ice would take behind the mapped line.  The viewer adds the change since today to the 1 km elevation of today.
Ice shelves: none of the maps show them.  Today's shelves are kept wherever the ice has let go of the bed, and none are drawn elsewhere.
usage: python pipeline/south.py"""
import json, os, sys, time
import numpy as np, netCDF4 as nc
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import raised
L, C = 3040.0, 4.0; NX = int(2 * L / C); g = -L + (np.arange(NX) + .5) * C; X, Y = np.meshgrid(g, g[::-1])           # the working grid, 4 km, north (0 E) up
E2 = 0.0818191908; _m = np.cos(np.radians(71)) / np.sqrt(1 - (E2 * np.sin(np.radians(71))) ** 2); _t = lambda f: np.tan(np.pi / 4 - f / 2) / ((1 - E2 * np.sin(f)) / (1 + E2 * np.sin(f))) ** (E2 / 2); KT = _t(np.radians(71)) / (6378.137 * _m)
RHO = 1028 / 910.0


def lonlat(x, y):
    t = np.hypot(x, y) * KT; f = np.pi / 2 - 2 * np.arctan(t)
    for _ in range(6): f = np.pi / 2 - 2 * np.arctan(t * ((1 - E2 * np.sin(f)) / (1 + E2 * np.sin(f))) ** (E2 / 2))
    return np.degrees(np.arctan2(x, y)), -np.degrees(f)


def sdist(m): return (distance_transform_edt(m) - distance_transform_edt(~m)) * C
def pism(a): return map_coordinates(np.ma.filled(a, 0).astype(float), [(Y + 3040) / 16, (X + 3040) / 16], order=1, mode="nearest")


def today():
    h = np.load("raw/work/bed30.npy", mmap_mode="r"); s = np.load("raw/work/surf60.npy", mmap_mode="r"); o = []
    for dy in (-1, 1):                                            # four points to a cell
        for dx in (-1, 1):
            lo, la = lonlat(X + dx, Y + dy); o.append((np.array(h[np.clip(((90 - la) * 120).astype(int), 0, h.shape[0] - 1), ((lo + 180) * 120).astype(int) % h.shape[1]]) / 2.0,
                                                      np.array(s[np.clip(((90 - la) * 60).astype(int), 0, s.shape[0] - 1), ((lo + 180) * 60).astype(int) % s.shape[1]]) / 2.0))
    b, s = (np.mean([q[k] for q in o], 0) for k in (0, 1)); t = s - b; ice = (t > 5) & (s > 1); fl = ice & (b < 0) & (s < t * 0.135)
    return b, np.where(ice, np.minimum(t, np.maximum(s, 1) * 9.3), 0), ice, fl, (ice & ~fl) | ((b > 0) & ~ice)


def step(ka):
    d = nc.Dataset("raw/pism/best6165.nc"); T = np.round(-np.array(d["time"][:]) / 31536e6).astype(int); i, i0 = int(np.where(T == ka)[0][0]), int(np.where(T == 0)[0][0])
    def grounded(i):
        h, b, s, m = d["thk"][i], d["topg"][i], d["usurf"][i], d["mask"][i]; f = (m == 3) & (h > 200); sl = float(np.ma.median((s - h * (1 - 1 / RHO))[f])); return sdist(pism(h - np.maximum(sl - b, 0) * RHO + np.where(b > sl, 50, 0)) > 0), pism(h), pism(np.maximum(s - sl, 0))
    (dp, hp, sp), (dp0, hp0, _) = grounded(i), grounded(i0); gone = np.minimum(G["d0"] + dp - dp0, np.maximum(dp, G["d0"]))      # an island does not grow because the mainland's ice came nearer
    A = [20, 15, 10, 5, 0]; k = min(ka, 20); a = next(q for q in A if q <= k); b = a if a == k else A[A.index(a) - 1]; w = 0 if a == b else (k - a) / (b - a); D = (1 - w) * G["r"][a] + w * G["r"][b]
    D = G["w"] * D + (1 - G["w"]) * gone; D = np.where(G["gr"], np.maximum(D, G["d0"]), D) if ka else G["d0"]      # never behind today's line
    dB = map_coordinates(G["dB"][int((21 - ka) * 2)], [89.5 - G["la"], G["lo"] + 179.5], order=1, mode="nearest"); Hf = np.maximum(-(G["b"] + dB), 0) * RHO; cap = 126 * np.sqrt(np.maximum(D, 0)); fix = (1 - w) * G["fix"][a] + w * G["fix"][b]; dH = hp - hp0 + fix; sp = sp + fix; T0 = G["t"]
    old = np.minimum(np.maximum(T0 + dH, 0), np.maximum(T0, Hf + cap)); new = np.clip(sp - G["b"] - dB, Hf + 0.3 * cap, Hf + cap); rock = (G["b"] > 0) & ~G["ice"]
    H = np.where(D <= 0, np.where(G["fl"], T0, 0), np.where(rock, np.maximum(dH, 0), np.where(G["ice"] & ~G["fl"], old, new))) if ka else T0
    Z = np.where((D > 0) | (G["b"] + dB > 0), G["b"] + dB + H, np.where(G["fl"], (1 - 1 / RHO) * T0, 0)); a2 = C * C / 1e6; iced = (D > 0) & ~(rock & (dH < 150)); stat = (ka, iced.sum() * a2, ((D <= 0) & G["fl"]).sum() * a2, H[iced | G["fl"]].sum() * C * C / 1e9, float(hp.sum() * C * C / 1e9), float(((dp > 0)).sum() * a2))
    q = D.reshape(NX // 2, 2, -1, 2).mean((1, 3)); q = np.where(q > 90, 90 + (q - 90) / 8, q)
    return np.clip(np.round(128 + q), 1, 255).astype(np.uint8), np.round(Z.reshape(NX // 4, 4, -1, 4).mean((1, 3)) + 200).clip(0, 8191).astype(np.uint16), stat


G = {}
if __name__ == "__main__":
    t0 = time.time(); b, t, ice, fl, gr = today(); lo, la = lonlat(X, Y); G.update(b=b, t=t, ice=ice, fl=fl, gr=gr, lo=lo, la=la, d0=sdist(gr), dB=np.load("raw/coarse_values.npy", mmap_mode="r")[:, 0], r={0: sdist(gr)})
    for ka in (20, 15, 10, 5):
        p = np.concatenate([raised.line(ka), [(300, 2100), (300, 0), (700, -1500)]]); im = Image.new("L", (NX, NX)); ImageDraw.Draw(im).polygon([((x + L) / C - .5, (L - y) / C - .5) for x, y in p], fill=1); G["r"][ka] = sdist(np.asarray(im).astype(bool) | gr)
    G["w"] = gaussian_filter((((lo < 0) | (lo > 158)) & ~((Y < -1800) & (X > 250))).astype(float), 60 / C)
    d = nc.Dataset("raw/pism/best6165.nc"); T = np.round(-np.array(d["time"][:]) / 31536e6).astype(int); hk = lambda ka: pism(d["thk"][int(np.where(T == ka)[0][0])]); h0 = hk(0); G["fix"] = {0: np.zeros_like(h0)}
    for ka in (20, 15, 10, 5):
        G["fix"][ka], o = raised.correction(ka, hk(ka) - h0, X, Y); print(ka, "ka: change of thickness misses the measured places by %d m on average, corrected %d m" % o)
    with ProcessPoolExecutor(8, mp_context=get_context("fork")) as ex: R = list(ex.map(step, range(21, -1, -1)))
    print("ka: grounded, shelves (1e6 km2), ice (1e6 km3) | PISM alone: ice, grounded"); [print("%3d: %6.2f %5.2f %6.2f | %6.2f %6.2f" % r[2]) for r in R]
    def sheet(path, P, cols=4):
        n, h, w = P.shape[:3]; rows = -(-n // cols); im = np.zeros((rows * h, cols * w, 3), np.uint8)
        for k in range(n): im[k // cols * h:(k // cols + 1) * h, k % cols * w:(k % cols + 1) * w] = P[k]
        Image.fromarray(im).save(path, lossless=True, quality=90, method=5, exact=True); print(path, im.shape, round(os.path.getsize(path) / 1e6, 2), "MB"); return cols, rows
    A = np.stack([r[0] for r in R] + [0 * R[0][0]] * 2); c1, r1 = sheet("data/south_gl.webp", np.stack([A[k:k + 3] for k in range(0, 24, 3)]).transpose(0, 2, 3, 1))
    H = np.stack([r[1] for r in R]); c2, r2 = sheet("data/south_s.webp", np.stack([H >> 8, H & 255, 0 * H], -1).astype(np.uint8), 5)
    m = json.load(open("data/meta.json")); m["south"] = dict(half=L, ages=list(range(21, -1, -1)), layers=24, cols=c1, rows=r1, hcols=c2, hrows=r2, hn=H.shape[1], off=200, kt=KT, e=E2, stat=[[round(float(v), 2) for v in r[2][:4]] for r in R]); json.dump(m, open("data/meta.json", "w"))
    np.savez("raw/work/south.npz", gl=A[:22], h=H); print(round(time.time() - t0, 1), "s")
