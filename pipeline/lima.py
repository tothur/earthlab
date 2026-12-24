"""The Landsat Image Mosaic of Antarctica (USGS, NASA, BAS, NSF; public domain), 240 m -> data/s/{level}/{x}_{y}.webp, meta.lima.
Kept in its own polar stereographic plane (71 S, 0 up): 512 px tiles with a border of one pixel, level 0 at 240 m, each further level half as fine, the last a
single tile.  Landsat sees nothing beyond 82.5 S; the
filling there has false colours in the rock, which are muted.  Transparent where the picture shows sea or sea ice: water is dark, and nothing is kept more than half a kilometre outside today's coast (ETOPO).
usage: python pipeline/lima.py       needs raw/work/lima.npy (fetch.sh)"""
import json, os, shutil, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from south import lonlat
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
P, X0, Y1, N, NT, Q = .2400105, -2668.15498, 2362.21497, 512, 64, 90
OX, OY = round((-NT * N / 2 * P - X0) / P), round((Y1 - NT * N / 2 * P) / P)          # whole pixels between the picture's corner and the pyramid's
WX, NY = X0 + OX * P, Y1 - OY * P                                                    # the pyramid's west and north edge, km
LIN = np.where(np.arange(256) / 255 <= .04045, np.arange(256) / 255 / 12.92, ((np.arange(256) / 255 + .055) / 1.055) ** 2.4).astype("f4")
def srgb(v): return np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055) * 255


def shore():
    """signed distance to today's coast (km, ice or land inside) on a 1 km grid"""
    b, s = (np.load(f"raw/work/{f}.npy", mmap_mode="r") for f in ("bed30", "surf60")); b, s = np.array(b[17000:], "f4") / 2, np.array(s[8500:], "f4") / 2; g = np.arange(6080) - 3039.5
    def rows(k):
        lo, la = lonlat(*np.meshgrid(g, -g[k:k + 760])); f = lambda a, q, o: map_coordinates(a, [(90 - la) * q - .5 - o, ((lo + 180) * q - .5) % a.shape[1]], order=1, mode="nearest"); u, v = f(b, 120, 17000), f(s, 60, 8500); return ((v - u > 5) & (v > 1)) | (u > 0)
    M = np.concatenate([rows(k) for k in range(0, 6080, 760)]); return gaussian_filter((distance_transform_edt(M) - distance_transform_edt(~M)).astype("f4"), 1)


def cut(j, i, h, w):
    """a window of the picture in pyramid pixels: linear rgb, alpha"""
    o = np.zeros((h, w, 3), np.uint8); a, b = j + OY, i + OX; j0, i0, j1, i1 = max(a, 0), max(b, 0), min(a + h, A.shape[0]), min(b + w, A.shape[1])
    if j1 > j0 and i1 > i0: o[j0 - a:j1 - a, i0 - b:i1 - b] = A[j0:j1, i0:i1]
    y = 3039.5 - (NY - (j + np.arange(h) + .5) * P); x = WX + (i + np.arange(w) + .5) * P + 3039.5; d = map_coordinates(D, np.meshgrid(y, x, indexing="ij"), order=1, mode="nearest")
    m = o.max(-1); have = m > 0; dark = m < 34; al = np.where(dark, d > 12, d > -.5); lin = LIN[o]; lin[~have] = MED; R = np.hypot(WX + (i + np.arange(w) + .5)[None] * P, NY - (j + np.arange(h) + .5)[:, None] * P)
    f = .85 * np.clip((850 - R) / 40, 0, 1)[..., None]; lin = lin * (1 - f) + f * lin.mean(-1, keepdims=True) * MED / MED.mean()        # black inside the coast is a gap in the picture: plain snow
    al &= have | (d > 4); return lin, al.astype("f4")


def half(c, a):
    f = lambda q: q.reshape(q.shape[0] // 2, 2, q.shape[1] // 2, 2, *q.shape[2:]).mean((1, 3)); al = f(a); return np.where(al[..., None] > 0, f(c * a[..., None]) / np.maximum(al, 1e-6)[..., None], f(c)), al


def save(l, x, y, c, a):
    if a.max() <= 0: return None
    if a.min() < 1:                                                   # colour carried a little way out under the transparent part, so that no dark rim shows
        w, s = a.copy(), c * a[..., None]
        for r in (2, 6): g = gaussian_filter(a, r); t = gaussian_filter(c * a[..., None], (r, r, 0)); n = w < .02; s[n] = t[n]; w[n] = g[n]
        c = np.where(a[..., None] >= .999, c, np.where(w[..., None] > 1e-3, s / np.maximum(w, 1e-3)[..., None], MED))
    im = np.concatenate([srgb(c), a[..., None] * 255], -1).round().clip(0, 255).astype(np.uint8); p = f"data/s/{l}/{x}_{y}.webp"
    Image.fromarray(im if a.min() < 1 else im[..., :3]).save(p, quality=Q, method=5, alpha_quality=90, exact=True); return l, f"{x}_{y}", os.path.getsize(p)


def block(b):                                                         # 4 x 4 tiles of level 0 with everything finer than level 3 over them
    bx, by = b; n, pad = 4 * N, 8; c, a = cut(by * n - pad, bx * n - pad, n + 2 * pad, n + 2 * pad); o = []
    if a.max() <= 0: return b, o, None
    for l in range(3):
        k, q = 4 >> l, pad >> l
        for y in range(k):
            for x in range(k): s = np.s_[q + y * N - 1:q + (y + 1) * N + 1, q + x * N - 1:q + (x + 1) * N + 1]; o.append(save(l, bx * k + x, by * k + y, c[s], a[s]))
        c, a = half(c, a)
    return b, [t for t in o if t], (c[1:-1, 1:-1].astype("f4"), a[1:-1, 1:-1].astype("f4"))


if __name__ == "__main__":
    t0 = time.time(); A = np.load("raw/work/lima.npy", mmap_mode="r"); D = shore()
    MED = LIN[np.array([208, 210, 232])]; shutil.rmtree("data/s", ignore_errors=True); [os.makedirs(f"data/s/{l}") for l in range(7)]
    B = NT // 4; m = N // 2; C3, A3 = np.tile(MED, (B * m, B * m, 1)).astype("f4"), np.zeros((B * m, B * m), "f4"); T = []
    with ProcessPoolExecutor(10, mp_context=get_context("fork")) as ex:
        for (bx, by), o, r in ex.map(block, [(x, y) for y in range(B) for x in range(B)], chunksize=2):
            T += o
            if r: C3[by * m:(by + 1) * m, bx * m:(bx + 1) * m], A3[by * m:(by + 1) * m, bx * m:(bx + 1) * m] = r
    c, a = C3, A3
    for l in range(3, 7):
        k = NT >> l; cp, ap = np.pad(c, ((1, 1), (1, 1), (0, 0)), mode="edge"), np.pad(a, 1)
        T += [t for t in (save(l, x, y, cp[y * N:(y + 1) * N + 2, x * N:(x + 1) * N + 2], ap[y * N:(y + 1) * N + 2, x * N:(x + 1) * N + 2]) for y in range(k) for x in range(k)) if t]; c, a = half(c, a)
    for l in range(7): q = [t for t in T if t[0] == l]; print("level", l, len(q), "tiles", round(sum(t[2] for t in q) / 1e6, 1), "MB")
    m = json.load(open("data/meta.json")); m["lima"] = dict(n=N, levels=7, x0=round(WX, 4), y1=round(NY, 4), km=P, tiles={str(l): [t[1] for t in T if t[0] == l] for l in range(7)}); json.dump(m, open("data/meta.json", "w")); print(round(time.time() - t0, 1), "s")
