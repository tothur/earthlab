"""The published future files against the CMIP7 numbers: reads data/f_*.webp and data/future.json as the viewer does and adds up the ice above flotation.
usage: python tests/test_future.py"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); sys.path.insert(0, "pipeline")
import south, future as F

J = json.load(open("data/future.json")); n = J["n"]; bad = 0
lo, la = south.lonlat(south.X, south.Y); b, H, *_ = south.today(); f = np.radians(-la); k0 = np.hypot(south.X, south.Y) * np.sqrt(1 - (south.E2 * np.sin(f)) ** 2) / (6378.137 * np.maximum(np.cos(f), 1e-6)); area = (south.C / k0) ** 2
at = lambda q, u, v: map_coordinates(q, [v * n - .5, u * n - .5], order=1, mode="nearest"); us, vs = (south.X + south.L) / 2 / south.L, (south.L - south.Y) / 2 / south.L
G = J["green"]; m = 1408; g = (np.arange(m) + .5) * G["w"] / m; X, Y = np.meshgrid(G["x0"] + g, G["y1"] - g); r = np.hypot(X, Y); gla = 90 - 2 * np.degrees(np.arcsin(r / 2 / F.R)); glo = np.degrees(np.arctan2(X, -Y)) - 45; gb, gH = F.etopo(glo, gla); ug, vg = (X - G["x0"]) / G["w"], (G["y1"] - Y) / G["w"]; cell = (G["w"] / m) ** 2
def lost(b, H, L, a): return float(((F.afloat(b, H) - F.afloat(b, np.maximum(H - L, 0) * (H > 0))) * a).sum() * 910 / 1028 / F.SEA)
for p, s in J["paths"].items():
    im = np.array(Image.open(f"data/f_{p}.webp").convert("RGB")).astype(int); v = (im[..., 0] << 8 | im[..., 1]) - J["off"]; row = []
    for i, y in enumerate(J["steps"][1:]):
        q = v[i * n:(i + 1) * n].astype(float); A = at(q[:, n:], us, vs); A = np.where((b > 0) & (H > 0), np.minimum(A, 0.85 * H), A); got = lost(b, H, A, area), lost(gb, gH, at(q[:, :n], ug, vg), cell)
        want = [np.interp(y, J["years"], s[k][0]) - np.interp(q0, J["years"], s[k][0]) for k, q0 in (("ais", 2015), ("gis", 2018))]; row.append("%d %.2f/%.2f %.2f/%.2f" % (y, got[0], want[0], got[1], want[1])); bad += abs(got[0] - want[0]) > 0.04 + 0.08 * want[0] or abs(got[1] - want[1]) > 0.02 + 0.08 * want[1]
    print(p, "drawn/CMIP7, Antarctica then Greenland:", "; ".join(row))
print("FAIL" if bad else "ok", bad); sys.exit(bool(bad))
