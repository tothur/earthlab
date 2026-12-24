"""ETOPO 2022 (30 arcsec) -> working grids in raw/work (north at the top, west at the left).

  bed30.npy    21600 x 43200, int16, ground under the ice, in half metres
  sill30.npy   same grid, int16, half metres: the sea level at which the ocean reaches this cell (its height, or the highest
               point on the lowest way there).  Low ground behind a barrier (Caspian, Dead Sea) is so kept dry.  Followed
               from the deep Pacific between -150 and +400 m: sea level itself never came near that, but ground pressed down
               by the ice was flooded that high above its height of today.
  surf60.npy   10800 x 21600, int16, ice surface (or ground), half metres;  thick60.npy  ice thickness today, m
usage: python pipeline/prep.py bed|surface|flood     (bed and surface can run side by side; flood needs bed)
"""
import os, sys, time
import numpy as np

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); os.makedirs("raw/work", exist_ok=True)
NY, NX = 21600, 43200
step = sys.argv[1]; T0 = time.time()
say = lambda *a: print(f"{time.time() - T0:6.1f}s", *a, flush=True)


def rows(name, y0, y1):
    """Rows y0..y1 counted from the north, in half metres."""
    import netCDF4
    d = netCDF4.Dataset(name); la = d["lat"]; v = d["z"]; up = la[1] > la[0]
    assert v.shape == (NY, NX) and abs(float(d["lon"][0]) + 180) < 0.01, (v.shape, float(d["lon"][0]))
    a = v[NY - y1:NY - y0][::-1] if up else v[y0:y1]
    a = np.ma.filled(a, np.nan)
    assert np.isfinite(a).all()
    return np.clip(np.round(a * 2), -32000, 32000).astype(np.int16)


def bed_part(j):
    m = np.lib.format.open_memmap("raw/work/bed30.npy", mode="r+"); m[j[0]:j[1]] = rows("raw/etopo/bed.nc", *j)


def surf_part(j):
    a = rows("raw/etopo/surface.nc", *j).astype(np.float32)
    m = np.lib.format.open_memmap("raw/work/surf60.npy", mode="r+")
    m[j[0] // 2:j[1] // 2] = np.round((a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4)


if __name__ == "__main__":
    if step in ("bed", "surface"):
        from multiprocessing import Pool
        f, shape, fn = ("bed30", (NY, NX), bed_part) if step == "bed" else ("surf60", (NY // 2, NX // 2), surf_part)
        np.lib.format.open_memmap(f"raw/work/{f}.npy", mode="w+", dtype=np.int16, shape=shape).flush()
        with Pool(6) as p:
            for i, _ in enumerate(p.imap_unordered(fn, [(y, min(y + 900, NY)) for y in range(0, NY, 900)])): pass
        a = np.load(f"raw/work/{f}.npy", mmap_mode="r"); say(step, "range, m", a[::20, ::20].min() / 2, a[::20, ::20].max() / 2)
    else:
        from flood import flood
        bed = np.load("raw/work/bed30.npy"); say("bed loaded")

        # The Turkish Straits are narrower than a cell and come out too shallow: cut them to their known sill depths
        for depth, line in ((-35, ((41.25, 29.15), (41.17, 29.07), (41.10, 29.06), (41.04, 29.03), (40.97, 28.98))),
                            (-65, ((40.46, 26.85), (40.40, 26.68), (40.25, 26.52), (40.20, 26.39), (40.14, 26.38), (40.01, 26.17)))):
            for (a0, o0), (a1, o1) in zip(line, line[1:]):
                for t in np.linspace(0, 1, 80):
                    y, x = int((90 - a0 - (a1 - a0) * t) * 120), int((o0 + (o1 - o0) * t + 180) * 120); bed[y, x] = min(bed[y, x], depth * 2)
        np.save("raw/work/bed30.npy", bed)
        F = np.full(bed.shape, 32767, np.int16)
        n = flood(bed, F, -300, 800, NY // 2, 2400); say("flooded cells", n)       # from 160 W on the equator
        # Land below the sea behind dikes thinner than a cell: dry (2 m) where the satellite sees land today.  Only on coasts known to be
        # diked, since muddy water (Amazon, Yangtze) has the colour of land
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None; c = np.asarray(Image.open("raw/bluemarble/july.jpg").convert("RGB")).astype(np.int16)
        green = np.repeat(np.repeat((c[..., 1] > c[..., 2]) & (c.sum(-1) > 70), 2, 0), 2, 1)
        diked = np.zeros(bed.shape, bool)
        for a0, a1, o0, o1 in ((51.2, 53.5, 3.3, 7.3), (53.0, 54.9, 7.0, 9.6), (52.2, 53.3, -0.6, 0.6), (29.6, 30.2, -90.6, -89.6), (44.6, 45.5, 11.8, 12.6)):
            diked[int((90 - a1) * 120):int((90 - a0) * 120), int((o0 + 180) * 120):int((o1 + 180) * 120)] = True      # Netherlands, German Bight, Fens, New Orleans, Po
        polder = diked & green & (F < 0) & (bed < 0) & (bed > -24); F[polder] = 4; say("polder cells", int(polder.sum()))
        np.save("raw/work/sill30.npy", F); say("sill saved")
        lat = lambda a: int((90 - a) * 120); lon = lambda o: int((o + 180) * 120)
        for nm, a, o in (("Black Sea", 43, 34), ("Marmara", 40.75, 28.2), ("Baltic", 57.5, 20), ("Hudson Bay", 60, -86), ("Mediterranean", 35, 18),
                         ("Red Sea", 20, 38.5), ("Persian Gulf", 27, 51), ("Japan Sea", 40, 135), ("Caspian", 40, 51), ("Dead Sea", 31.5, 35.5),
                         ("Flevoland", 52.5, 5.6), ("Dogger", 54.7, 2.3), ("Carpentaria", -13, 139), ("Death Valley", 36.2, -116.8), ("Lake Eyre", -28.5, 137.3)):
            print(f"  {nm:14} bed {bed[lat(a), lon(o)] / 2:8.1f}  reached at {F[lat(a), lon(o)] / 2 if F[lat(a), lon(o)] < 32767 else 'never'}")
