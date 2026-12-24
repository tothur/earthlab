"""Working grids + Blue Marble -> the tile pyramid the viewer streams.

Tiles split longitude/latitude into 2^(z+1) x 2^z squares of 675 x 675 cells (z 0..5; z 5 is ETOPO's own 30 arcsec grid),
each with one extra cell on every side so that neighbours join without a seam.
  data/h/z/x_y.webp   lossless.  R,G: height code (meta.tiles.levels gives metres: 1 m steps near sea level, coarser far
                      from it).  B: where the ocean needs a higher level than the cell's own height to get in:
                      0 none; 1..100 that level, -150 + 2(B-1) m; 101..200 the same for the large basins that stay
                      lakes when cut off; 201..254 the level 50 + 7(B-201) m, only where the ground was once pressed down by
                      ice; 255 never
  data/i/z/x_y.webp   lossless, z <= 4, only near today's ice sheets.  R,G: thickness (m); B: signed distance to the edge
                      (128 + 2 km)
  data/c/z/x_y.webp   colour, z <= 4 (Blue Marble's own grid).  The sea is replaced by the nearest land's colour, for the
                      shelves that were land.
usage: python pipeline/tiles.py heights|ice|colour     (independent; can run side by side)
"""
import json, os, sys, time
import numpy as np
from multiprocessing import get_context
from PIL import Image
from scipy.ndimage import distance_transform_edt, label, gaussian_filter, binary_dilation, binary_opening, map_coordinates

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
Image.MAX_IMAGE_PIXELS = None
N, ZMAX = 675, 5
T0 = time.time(); say = lambda *a: print(f"{time.time() - T0:6.1f}s", *a, flush=True)
G = {}                                                           # the current level's grids, shared with forked workers


def code_levels():
    up = [0.0]
    while up[-1] < 9000: up.append(up[-1] + (1.0 if up[-1] < 250 else min(8.0, up[-1] * 0.004)))
    dn = [0.0]
    while dn[-1] < 11200: dn.append(dn[-1] + (1.0 if dn[-1] < 250 else dn[-1] * 0.008))
    return np.array([-v for v in dn[:0:-1]] + up)


LEVELS = code_levels(); MID = (LEVELS[1:] + LEVELS[:-1]) / 2


def cut(a, z, x, y):
    """Tile x, y with its one-cell border: wraps in longitude, repeats the last row at the poles."""
    n = N * 2 ** z; ys = np.clip(np.arange(y * N - 1, (y + 1) * N + 1), 0, n - 1); xs = np.arange(x * N - 1, (x + 1) * N + 1) % (2 * n)
    if 0 < x < 2 ** (z + 1) - 1: return a[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1][ys - ys[0]] if ys[0] else a[:ys[-1] + 1, xs[0]:xs[-1] + 1][ys]
    return a[ys][:, xs]


def save(img, kind, z, x, y, **kw):
    p = f"data/{kind}/{z}"; os.makedirs(p, exist_ok=True); f = f"{p}/{x}_{y}.webp"
    Image.fromarray(img).save(f, **kw); return os.path.getsize(f)


def pressed(z, x, y):
    """Where the ground was ever more than 20 m lower against the sea than today, from the 1 degree fields."""
    if "p" not in G: G["p"] = map_coordinates(np.load("raw/coarse_values.npy", mmap_mode="r")[:, 0].min(0), np.mgrid[0:180, 0:360], order=1)
    s = 180 / 2 ** z / N; la = 90 - (np.arange(y * N - 1, (y + 1) * N + 1) + .5) * s; lo = (np.arange(x * N - 1, (x + 1) * N + 1) + .5) * s - 180
    return map_coordinates(G["p"], np.meshgrid(89.5 - la, lo + 179.5, indexing="ij"), order=1, mode="nearest") < -20


def height_tile(j):
    z, x, y = j; h = cut(G["h"], z, x, y) / 2.0; s = cut(G["s"], z, x, y)
    if z == ZMAX and h.max() < -200: return j, 0                  # deep sea: level 4 will do
    c = np.searchsorted(MID, h); B = np.zeros(h.shape, np.uint8)
    lev = np.clip((s / 2.0 + 150) / 2 + 1, 1, 100).round()
    low = pressed(z, x, y); high = low & (s > 96) & (s < 32767) & (s - 12.0 > 2 * h)     # low: once pressed down
    s = np.where(s > 60, 32767, s)                                # elsewhere the sea never came above 30 m
    behind = (s > cut(G["h"], z, x, y)) & (s > -300);        # at -300 the fill began: open sea, no barrier
    dry = (s == 32767) | (s > 96)
    B[behind] = lev[behind]; lk = behind & cut(G["l"], z, x, y); B[lk] = lev[lk] + 100
    B[dry & (h < 60)] = 255
    if low.any():
        t = cut(G["s"], z, x, y); up = low & (t > 60) & (t < 32767); B[up] = 0
        mid = up & (t <= 96) & (t > 2 * h); B[mid] = np.clip((t[mid] / 2.0 + 150) / 2 + 1, 1, 100).round()
        B[high] = np.clip(np.round((t[high] / 2.0 - 50) / 7) + 201, 201, 254); B[low & (t == 32767) & (h < 400)] = 255
    return j, save(np.stack([c >> 8, c & 255, B], -1).astype(np.uint8), "h", z, x, y, lossless=True, quality=60, method=4, exact=True)


def half(a, how):
    q = np.stack([a[::2, ::2], a[1::2, ::2], a[::2, 1::2], a[1::2, 1::2]])
    if how == "mean": return np.round(q.astype(np.float32).mean(0)).astype(a.dtype)
    return np.sort(q, 0)[1]                                       # lower median: keeps the levels that occur


def strips(fn, a, *r):
    """fn over horizontal strips in threads (numpy releases the lock)."""
    from concurrent.futures import ThreadPoolExecutor
    k = max(2, a.shape[0] // 12 // 2 * 2); ys = range(0, a.shape[0], k)
    with ThreadPoolExecutor(6) as ex: return np.concatenate(list(ex.map(lambda y: fn(a[y:y + k], *r), ys)))


def put_meta(key, val):
    import fcntl
    with open("data/.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX); p = "data/meta.json"; m = json.load(open(p)); m.setdefault("tiles", {})[key] = val; m["tiles"]["stamp"] = int(time.time())
        json.dump(m, open(p, "w"))


def call(j): return G["fn"](j)


def run(fn, kind, zs, level):
    ok, total = {}, 0
    for z in zs:
        level(z)
        G["fn"] = fn                                             # fork: the workers see this level's grids without copying them
        with get_context("fork").Pool(12) as p: r = p.map(call, [(z, x, y) for y in range(2 ** z) for x in range(2 ** (z + 1))], chunksize=4)
        ok[z] = [f"{x}_{y}" for (_, x, y), n in r if n]; b = sum(n for _, n in r); total += b
        say(kind, "level", z, len(ok[z]), "tiles", round(b / 1e6, 1), "MB")
    put_meta(kind, ok); say(kind, "total", round(total / 1e6, 1), "MB")


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "heights":
        h = np.load("raw/work/bed30.npy"); s = np.load("raw/work/sill30.npy"); say("loaded")
        # large basins of today's sea that a lower sea level cuts off: they stay lakes, filled to their sill
        def basin(j):                                            # depth below the sill, the deepest of each 4 x 4 cells
            q, f = h[j:j + 1800], s[j:j + 1800]; d = np.where((f > q) & (f < -2) & (f > -300), np.minimum(f.astype(np.int32) - q, 32000), 0).astype(np.int16)
            return d.reshape(q.shape[0] // 4, 4, -1, 4).max((1, 3))
        a = np.concatenate([basin(j) for j in range(0, h.shape[0], 1800)])
        lb, n = label(a > 0); lat = np.radians(90 - (np.arange(a.shape[0]) + .5) * 180 / a.shape[0])
        area = np.bincount(lb.ravel(), weights=np.repeat(np.cos(lat) * (111.2 / 30) ** 2, a.shape[1]), minlength=n + 1)
        deep = np.zeros(n + 1); np.maximum.at(deep, lb.ravel(), a.ravel() / 2.0)
        cells = np.maximum(np.bincount(lb.ravel(), minlength=n + 1), 1); mean = np.bincount(lb.ravel(), weights=a.ravel() / 2.0, minlength=n + 1) / cells
        keep = (area > 8000) & (mean > 14); keep[0] = False
        for k in np.argsort(-area * keep)[:keep.sum()][:14]:
            yy, xx = np.unravel_index(np.argmax(lb == k), lb.shape); print(f"   basin {area[k]:9.0f} km2, {deep[k]:5.0f} m below its sill, near {90 - yy / 30:.1f} {xx / 30 - 180:.1f}")
        lk = np.repeat(np.repeat(keep[lb], 4, 0), 4, 1) & (s > h) & (s < -2); say("basins kept", int(keep.sum())); del a, lb
        put_meta("levels", [round(float(v), 2) for v in LEVELS]); put_meta("n", N)
        P = {ZMAX: (h, s, lk)}
        for z in range(ZMAX - 1, -1, -1):
            H, S, L = P[z + 1]; P[z] = (strips(half, H, "mean"), strips(half, S, "med"), strips(lambda q: q[::2, ::2], L))
        say("pyramid")

        def level(z): G["h"], G["s"], G["l"] = P[z]
        run(height_tile, "h", range(ZMAX + 1), level)
    elif what == "ice":
        bed = np.load("raw/work/bed30.npy", mmap_mode="r"); b = strips(half, bed, "mean") / 2.0; s = np.load("raw/work/surf60.npy") / 2.0
        t = s - b; ice = binary_opening((t > 5) & (s > 1), iterations=1)       # the two files differ by odd cells elsewhere
        t = np.where(ice, np.minimum(t, np.maximum(s, 1) * 9.3), 0)   # afloat (ice shelves): thickness from the height above the sea
        km = 111.195 * 180 / b.shape[0]; d = np.full(b.shape, -64, np.float32)
        for sl in (slice(0, 3900), slice(b.shape[0] - 3900, None)):   # Greenland and the Arctic; Antarctica
            i = ice[sl]; r = slice(None, None, 1); d[sl] = np.where(i, distance_transform_edt(i), -distance_transform_edt(~i)) * km
        say("ice today, area 1e6 km2", round(float((ice * np.cos(np.radians(90 - (np.arange(b.shape[0]) + .5) * 180 / b.shape[0]))[:, None]).sum() * km * km / 1e6), 2))
        P = {4: (t.astype(np.float32), np.clip(d, -64, 63))}
        for z in (3, 2, 1, 0): P[z] = tuple(strips(lambda q: (q[::2, ::2] + q[1::2, ::2] + q[::2, 1::2] + q[1::2, 1::2]) / 4, q) for q in P[z + 1])

        def level(z): G["t"], G["d"] = P[z]

        def ice_tile(j):
            z, x, y = j; d = cut(G["d"], z, x, y)
            if d.max() < -40: return j, 0
            t = np.round(cut(G["t"], z, x, y)).astype(int)
            return j, save(np.stack([t >> 8, t & 255, np.clip(np.round(128 + 2 * d), 0, 255)], -1).astype(np.uint8), "i", z, x, y, lossless=True, quality=60, method=4, exact=True)
        run(ice_tile, "i", range(5), level)
    else:
        c = np.asarray(Image.open("raw/bluemarble/july.jpg").convert("RGB")); say("colour", c.shape)
        bed = np.load("raw/work/bed30.npy", mmap_mode="r"); sill = np.load("raw/work/sill30.npy", mmap_mode="r")
        sea = (np.maximum(bed[::2, ::2], sill[::2, ::2]) < 0)
        r, g, b = (c[..., k].astype(np.int16) for k in range(3))
        blue = (b > r + 4) & (b >= g) & (r + g + b < 160)            # open water in the mosaic
        near = binary_dilation(sea, iterations=6)
        sea = binary_dilation(sea & blue, iterations=2) | (sea & ~blue & (r + g + b < 60)) | (blue & near)
        say("sea share", round(float(sea.mean()), 3))
# a smooth fill from the land around: averages over ever wider circles, the narrowest that finds enough land;
        # pixels near the shore and lakes are left out of the average, being half water
        k = 8; hh, ww = sea.shape; m = lambda q: q.reshape(hh // k, k, ww // k, k, *q.shape[2:]).mean((1, 3))
        src = ~(binary_dilation(sea, iterations=4) | blue | (c.min(-1) > 120));   # nor snow
        W = m(src.astype(np.float32)); Q = m(c * src[..., None].astype(np.float32))
        fill = np.zeros_like(Q); left = np.ones(W.shape, np.float32)
        for sg in (3, 6, 12, 24, 48, 96, 192):
            md = ("nearest", "wrap"); wt = gaussian_filter(W, sg, mode=md, truncate=3); v = np.stack([gaussian_filter(Q[..., j], sg, mode=md, truncate=3) for j in range(3)], -1) / np.maximum(wt, 1e-6)[..., None]
            use = left * np.clip((wt - 0.05) / 0.25, 0, 1) if sg < 192 else left; fill += use[..., None] * v; left = left - use
        big = np.stack([np.asarray(Image.fromarray(fill[..., j]).resize((ww, hh), Image.BICUBIC)) for j in range(3)], -1)
        P = {4: np.where(sea[..., None], np.clip(np.round(big), 0, 255), c).astype(np.uint8)}; say("filled")
        for z in (3, 2, 1, 0): P[z] = strips(half, P[z + 1], "mean")

        def level(z): G["c"] = P[z]

        def colour_tile(j): return j, save(cut(G["c"], *j), "c", *j, quality=82, method=4)
        run(colour_tile, "c", range(5), level)
