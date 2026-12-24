"""Does the reconstruction give what is known?  Land bridges at 1 km, today's coast, the area of land.

Published dates are approximate, from the general literature, for comparison only; nothing is tuned to them.
usage: python pipeline/check.py
"""
import json, os, sys
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from scipy.ndimage import label, map_coordinates

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
bed = np.load("raw/work/bed30.npy", mmap_mode="r"); sill = np.load("raw/work/sill30.npy", mmap_mode="r"); C = np.load("raw/coarse_values.npy")


def field(k, i, la, lo):
    return map_coordinates(C[i, k], [90 - la - 0.5, lo + 180 - 0.5], order=3, prefilter=False, mode="grid-wrap")


def window(s, n, w, e, d=1):
    y = slice(int((90 - n) * 120), int((90 - s) * 120), d); x = slice(int((w + 180) * 120), int((e + 180) * 120), d)
    h = np.maximum(bed[y, x].astype(np.float32), sill[y, x].astype(np.float32)) / 2
    la = 90 - (np.arange(21600)[y] + .5) / 120; lo = -180 + (np.arange(43200)[x] + .5) / 120
    return h, *np.meshgrid(la, lo, indexing="ij")


BRIDGES = [("Britain - continent", (48, 60, -8, 13), (51.8, -0.5), (50.5, 4.5), "9 to 8"), ("Ireland - Britain", (50, 58, -11, 0), (53.3, -7.5), (52.5, -1.5), "16 to 14"),
           ("Siberia - Alaska", (58, 70, -180, -155), (66.8, -173.5), (65.5, -162.5), "13 to 11"), ("Malaya - Sumatra", (-6, 8, 95, 119), (3.5, 102.5), (-1, 102), "11 to 9"),
           ("Malaya - Borneo", (-6, 8, 95, 119), (3.5, 102.5), (1, 112), "12 to 10"), ("Australia - New Guinea", (-20, -6, 130, 146), (-15, 143), (-8, 142), "9 to 7"),
           ("Australia - Tasmania", (-44, -36, 141, 151), (-37, 146), (-42, 146.5), "15 to 13"), ("India - Sri Lanka", (5, 12, 76, 83), (10, 78), (7.5, 80.7), "8 to 7")]


def bridge(b):
    name, (s, n, w, e), p, q, pub = b; h, la, lo = window(s, n, w, e); at = lambda a: (int((n - a[0]) * 120), int((a[1] - w) * 120))
    D = [field(0, i, la[::10, ::10], lo[::10, ::10]).astype(np.float32) for i in range(43)]          # smooth: every tenth cell will do
    up = lambda d: np.repeat(np.repeat(d, 10, 0), 10, 1)[:h.shape[0], :h.shape[1]]
    joined = []
    for k in np.arange(21, -0.01, -0.25):
        t = (21 - k) * 2; i = min(int(t), 41); land = h + up(D[i] + (D[i + 1] - D[i]) * (t - i)) >= 0
        l, _ = label(land); joined.append(bool(l[at(p)] and l[at(p)] == l[at(q)]))
    ks = np.arange(21, -0.01, -0.25); last = ks[np.flatnonzero(joined)[-1]] if any(joined) else None
    return f"  {name:24} " + (f"parts after {last:5.2f} ka" if last else "never joined      ") + f"   published about {pub} ka"


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as ex: print("Land bridges (ICE-7G on 1 km elevation, quarter-thousand-year steps)", *ex.map(bridge, BRIDGES), sep="\n")
    h, la, lo = window(-90, 90, -180, 180, 12); A = np.cos(np.radians(la)) * (111.195 / 10) ** 2 / 1e6
    base = None
    for i in (42, 26, 14, 0):
        dB = field(0, i, la, lo); ice = field(2, i, la, lo) > 0; land = (h + dB >= 0) | ice; a = (A * land).sum(); base = base or a
        print(f"  {21 - i / 2:4.1f} ka: land and grounded ice {a:6.1f} M km2 ({a - base:+5.1f}), ice {(A * ice).sum():5.1f} M km2")
    print("  today, elsewhere published: land about 149 M km2 with Antarctica's ice shelves; ice sheets about 15.7 M km2")
