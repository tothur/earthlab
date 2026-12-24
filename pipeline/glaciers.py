"""Mapped mountain glaciers (GLACIMONTIS, Lima et al.) -> data/m/z/x_y.webp, on the same tiles as the elevation (z 0..5), only
where there is any.  R: the share of each cell under ice at the local last glacial maximum, 0..255, left out where the Alpine
simulation (alps.py, run first) shows moving ice instead.  G: the same for all, with the bare peaks inside the ice (up to
500 km2) filled in, so that its half-way line is the outer edge.

The outlines are each range's largest extent between 57,000 and 14,000 years ago; they are not of one date, and say nothing
about how the ice went.  Drawn at 4 x 4 points per 30 arcsec cell, so that valley glaciers narrower than a cell keep their area.
usage: python pipeline/glaciers.py
"""
import json, os, sys
import numpy as np
from multiprocessing import get_context
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation, label
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shp, tiles
from tiles import G, N, cut, half, run, save, say, strips

SRC, Z, S = "raw/glacimontis/shp/Shapefiles/FilteredReconstructedPaleoglaciers", 5, 4
R = 6378137.0


def rings():
    out = []
    for _, parts in shp.read(SRC):
        for q in parts:
            lon = np.degrees(q[:, 0] / R); lat = np.degrees(2 * np.arctan(np.exp(q[:, 1] / R)) - np.pi / 2)
            out.append((abs(float(np.sum(q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1]))) / 2, float(np.sum((q[1:, 0] - q[:-1, 0]) * (q[1:, 1] + q[:-1, 1]))) > 0, lon, lat, (lon.min(), lon.max(), lat.min(), lat.max())))
    return sorted(out, key=lambda r: -r[0])                       # large first: a hole erases, an island in it draws again


def one(j):
    x, y = j; s = 180 / 2 ** Z; w, n = -180 + x * s, 90 - y * s; k = N * S / s
    mine = [r for r in G["rings"] if r[4][0] < w + s and r[4][1] > w and r[4][2] < n and r[4][3] > n - s]
    if not mine: return j, None
    out = []
    for fill_peaks in (False, True):
        im = Image.new("L", (N * S, N * S)); d = ImageDraw.Draw(im)
        for area, solid, lon, lat, box in mine:
            if fill_peaks and not solid and area * np.cos(np.radians(box[2])) ** 2 < 500e6: continue
            d.polygon(list(zip(((lon - w) * k - .5).tolist(), ((n - lat) * k - .5).tolist())), fill=255 if solid else 0)
        out.append(np.round(np.asarray(im).reshape(N, S, N, S).mean((1, 3))).astype(np.uint8))
    return j, out if out[1].any() else None


def tile(j):
    a = np.stack([cut(q, *j) for q in G["m"]] + [np.zeros((N + 2, N + 2), np.uint8)], -1); return j, save(a, "m", *j, lossless=True, quality=60, method=4) if a.any() else 0


if __name__ == "__main__":
    G["rings"] = rings(); say(len(G["rings"]), "rings,", sum(not r[1] for r in G["rings"]), "holes")
    m, e = (np.zeros((N * 2 ** Z, N * 2 ** (Z + 1)), np.uint8) for _ in "me")
    with get_context("fork").Pool(12) as p:
        for (x, y), a in p.imap_unordered(one, [(x, y) for y in range(2 ** Z) for x in range(2 ** (Z + 1))], chunksize=8):
            if a is not None: sl = np.s_[y * N:(y + 1) * N, x * N:(x + 1) * N]; m[sl], e[sl] = a
    lat = np.radians(90 - (np.arange(m.shape[0]) + .5) * 180 / m.shape[0]); say("area, 1e6 km2", round(float((m.sum(1) / 255 * np.cos(lat)).sum() * (111.195 / 120) ** 2 / 1e6), 3))
    np.save("raw/work/glaciers30.npy", m)
    # the mapped glaciers that the simulated Alpine ice overlaps: only their edge is drawn
    A = json.load(open("data/meta.json"))["alps"]; nx, ny = A["nx"], A["ny"]; now = np.asarray(Image.open("data/alps.webp").convert("RGB"))[:ny, :nx, 2] > 128
    r0, r1, c0, c1 = int((90 - A["north"]) * 120), int((90 - A["south"]) * 120), int((A["west"] + 180 - 1) * 120), int((A["east"] + 180) * 120)
    lb, n = label(e[r0:r1, c0:c1] > 60, np.ones((3, 3))); la, lo = 90 - (np.arange(r0, r1) + .5) / 120, (np.arange(c0, c1) + .5) / 120 - 180
    iy = ((A["north"] - la) / (A["north"] - A["south"]) * ny).astype(int).clip(0, ny - 1); ix = np.floor((lo - A["west"]) / (A["east"] - A["west"]) * nx).astype(int); sim = now[np.ix_(iy, ix.clip(0))] & (ix >= 0)
    hit = np.unique(lb[sim & (lb > 0)]); kill = binary_dilation(np.isin(lb, hit), iterations=2); m[r0:r1, c0:c1][kill] = 0; say("mapped glaciers shown by the simulation:", len(hit), "of", n)
    P = {Z: (m, e)}
    for z in range(Z - 1, -1, -1): P[z] = tuple(strips(half, q, "mean") for q in P[z + 1])

    def level(z): G["m"] = P[z]
    run(tile, "m", range(Z + 1), level)
