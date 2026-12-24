"""Checks the published files of the older epoch: python tests/test_old.py"""
import json, os, numpy as np
from PIL import Image
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); Image.MAX_IMAGE_PIXELS = None
M = json.load(open("data/meta.json")); O = M["old"]; T = O["times"]; im = lambda f: np.asarray(Image.open(f"data/{f}.webp").convert("RGB")).astype(int)
def panel(a, i, cols, h, w, x0=0): return a[i // cols * h:i // cols * h + h, x0 + i % cols * w:x0 + i % cols * w + w]
assert T == sorted(T, reverse=True) and T[-2:] == [21, 0]
# the join: 21,000 years ago and today are the same in both sets
a, b = im("old_coarse"), im("coarse"); C = M["coarse"]
for k, (f, g) in enumerate(zip(O["fields"], C["fields"])):
    v = lambda s, i, c, q: (lambda p: (p[..., 0] * 256 + p[..., 1]) * q["step"] + q["off"])(panel(s, i, c, 180, 360, k * c * 360))
    for i, j in ((len(T) - 2, 0), (len(T) - 1, len(C["times"]) - 1)): d = np.abs(v(a, i, O["cols"], f) - v(b, j, C["cols"], g)).max(); assert d <= (f["step"] + g["step"]) / 2 + 1e-6, (f["name"], T[i], d)
for n in ("land", "climate", "biome"):
    a, b = im("old_" + n), im(n)
    for i, j in ((len(T) - 2, 0), (len(T) - 1, 42)): assert (panel(a, i, O["cols"], 180, 360) == panel(b, j, M["land"]["cols"], 180, 360)).all(), n
a, b = im("old_southgl"), im("south_gl"); S = O["south"]; n = len(S["ages"]) - 1; assert (panel(a, n // 3, S["cols"], 760, 760)[..., n % 3] == panel(b, 0, M["south"]["cols"], 760, 760)[..., 0]).all()
# the ice drawn explains the sea level, except where the page says it does not
for s in O["series"][:-1]:
    left = -s["sea"] - sum(s["north"]) - s["green"] - s["ant"]
    if s["ka"] >= 131 or 57 < s["ka"] <= 73: assert abs(left) < 9, (s["ka"], left)
    assert -9 < left < 56, (s["ka"], left)
sea = dict(map(tuple, O["sea"])); assert 5 <= sea[125] <= 7 and -130 < sea[140] < -110 and sea[21] == M["series"][0]["sea"]
e = next(s for s in O["series"] if s["ka"] == 125); assert -3.2 < e["green"] < -2.3 and -3.5 < e["ant"] < -1.5
print("older epoch: join, sea level budget and Eemian losses fine; most sea level without ice", max((round(-s["sea"] - sum(s["north"]) - s["green"] - s["ant"]), s["ka"]) for s in O["series"][:-1]))
