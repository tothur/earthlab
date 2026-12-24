"""The opening moment (21,000 years ago) alone, cut out of the finished sheets, so that the page can draw the globe before the other 42 steps
arrive.  Run last, after every other step.  -> data/first_{coarse,land,alps,na,eu,southgl,souths}.webp"""
import json, os, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
M = json.load(open("data/meta.json")); C, L, A = M["coarse"], M["land"], M["alps"]
rd = lambda f: np.asarray(Image.open(f"data/{f}.webp").convert("RGB"))
def wr(k, a): p = f"data/first_{k}.webp"; Image.fromarray(a).save(p, lossless=True, quality=100, method=6, exact=True); assert (np.asarray(Image.open(p).convert("RGB")) == a).all(); print(p, a.shape, os.path.getsize(p) // 1000, "kB")

a, nx, ny, w = rd("coarse"), C["nx"], C["ny"], C["cols"] * C["nx"]
o = np.concatenate([a[:ny, k * w:k * w + nx] for k in range(3)], 1).copy()        # the three fields of step 0 ...
o[..., 2] = 0; o[:, :nx, 2] = a[:ny, :nx, 2]; o[:, nx:2 * nx, 2] = a[:ny, w:w + nx, 2]    # ... and today's bare ground in blue, as in the full sheet
wr("coarse", o)
wr("land", rd("land")[:L["ny"], :L["nx"]])
a = rd("alps_lo"); wr("alps", a[:a.shape[0] // A["rows"], :a.shape[1] // A["cols"]])
for k, E in M["margins"].items():                                                 # R: the first map; B: where the map counts (the last layer)
    a = rd(f"edge_{k}_lo"); h, w = a.shape[0] // E["rows"], a.shape[1] // E["cols"]; q = lambda l: a[l // 3 // E["cols"] * h:, l // 3 % E["cols"] * w:][:h, :w, l % 3]
    wr(k, np.stack([q(0), 0 * q(0), q(E["layers"] - 1)], -1))
S = M["south"]; n = rd("south_gl").shape[1] // S["cols"]; wr("southgl", rd("south_gl")[:n, :n] * np.array([1, 0, 0], np.uint8))
a = rd("south_s"); n, k = S["hn"], len(S["ages"]) - 1; wr("souths", np.concatenate([a[:n, :n], a[k // S["hcols"] * n:, k % S["hcols"] * n:][:n, :n]], 1))      # 21,000 years ago, and today
