"""Vegetation, temperature and rain from 191,000 to 21,000 years ago -> data/old_{land,climate,biome}.webp and meta.old.gmst.  Run after vegetation.py and old.py.

As in vegetation.py: today's natural vegetation, changed only where a model has a different biome then and now.  Here there is one model (Krapp et al. 2021: a statistical
model fitted to HadCM3 runs of the last 120,000 years, every 1,000 years, 0.5 degrees) and no pollen in this collection to correct it.  Each step is the mean of the
thousands of years it stands for.
  The Sahara: the model brings too little rain, as for the last 21,000 years.  When it was green comes from the dark layers (sapropels S5, S4, S3) that Nile floods left in the
  Mediterranean (Grant et al. 2016: 128.3-121.5, 107.8-101.8, 85.8-80.8 ka); what it looked like is borrowed from 10,000 years ago (HadCM3, as in vegetation.py).
  Temperature: difference from the model's own present, over ice-free land only.  Its Eemian is cooler than today, against the evidence; between 131 and 116 ka one number is
  added everywhere so that the mean is 1 degree above the preindustrial, the middle of the IPCC's 0.5 to 1.5 (AR6, medium confidence).
usage: python -W ignore pipeline/old_land.py"""
import json, os, sys, numpy as np, netCDF4 as nc
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import vegetation as V
from PIL import Image
from scipy.ndimage import gaussian_filter
M = json.load(open("data/meta.json")); T = M["old"]["times"][:-1]; K = "raw/old/krapp/"; B, T1, P = (nc.Dataset(K + f)[v] for f, v in (("biome_v2.3.0.nc", "biome"), ("bio01_v1.4.0.nc", "bio01"), ("bio12_v1.4.0.nc", "bio12"))); NT = B.shape[0] - 1
def ages(i):                                                      # the thousands of years a step stands for
    a = (T[i - 1] + T[i]) / 2 if i else T[0]; b = (T[i] + T[i + 1]) / 2 if i < len(T) - 1 else T[i]; return [k for k in range(int(np.ceil(b)), int(a) + 1) if k <= 191] or [T[i]]
f1 = lambda v, k: np.ma.filled(v[NT - k].astype(float), np.nan)[::-1]
def deg(a): o = a.reshape(180, 2, 360, 2); n = np.isfinite(o).sum((1, 3)); return np.where(n > 1, np.nansum(o, (1, 3)) / np.maximum(n, 1), np.nan)
def biomes(k):
    b = np.nan_to_num(f1(B, k)).astype(int); t, r = np.nan_to_num(f1(T1, k)), np.nan_to_num(f1(P, k)); c = V.BIOME4[np.clip(b, 0, 28)].copy(); c[(b == 27) & (t < 5)] = 8; c[(b == 13) & (r > 1000)] = 5; return V.shares(c, 2)
mean = lambda f, k: np.mean([f(q) for q in k], 0)
NOW = [0, 1, 2]; s0, t0, r0 = mean(biomes, NOW), mean(lambda k: deg(f1(T1, k)), NOW), mean(lambda k: deg(f1(P, k)), NOW)
def wet(k): return max(float(V.smooth(b - .8, b + .8, k) * (1 - V.smooth(a - .8, a + .8, k))) * s for a, b, s in ((128.3, 121.5, 1.0), (107.8, 101.8, .75), (85.8, 80.8, .75)))      # the strength of the last two is a guess
G10 = V.sahara(9.5); W = np.cos(np.radians(V.LA)); young = np.load("raw/work/veg.npz")

p = V.TRUST * V.change(mean(biomes, [21]), s0) + (1 - V.TRUST) * V.pnv; p = p * (1 - V.SAH[..., None]) + (.5 * p + .5 * V.pnv) * V.SAH[..., None]; FIX = young["F"][0] - p
F, dT, dS, R, GM = [], [], [], [], []; g21 = M["land"]["gmst"][0]
raw = lambda k: (lambda d: float(np.average(d[np.isfinite(d) & (np.abs(V.LA) < 60)], weights=W[np.isfinite(d) & (np.abs(V.LA) < 60)])) * 1.26)(deg(f1(T1, k)) - t0)      # 1.26: land to globe, from the last 21,000 years against LGMR (misfit 0.7)
for i, t in enumerate(T):
    k = ages(i); s = V.change(mean(biomes, k), s0); p = V.TRUST * s + (1 - V.TRUST) * V.pnv; w = np.mean([wet(q) for q in k]); sah = V.pnv * (1 - w) + G10 * w; p = p * (1 - V.SAH[..., None]) + (.5 * p + .5 * sah if w == 0 else sah) * V.SAH[..., None]
    d = mean(lambda q: deg(f1(T1, q)), k) - t0; r = mean(lambda q: deg(f1(P, q)), k); m = float(np.mean([raw(q) for q in k])); e = float(V.smooth(116, 119, t) * (1 - V.smooth(128, 131, t))); add = e * (1.0 - m); g = m + add; w21 = float(1 - V.smooth(21, 27, t)); g = g * (1 - w21) + g21[1] * w21
    bad = ~np.isfinite(d); d = np.where(bad, 0, d + add / 1.26); sd = np.where(bad, 12.75, .8 + .12 * np.abs(d) + .4 * e)
    p = np.clip(p + FIX * np.clip(g / g21[1], 0, 1), 0, None)      # what pollen and the other models put right 21,000 years ago, in proportion to the cold
    if t == 21: p = young["F"][0]; d, sd, r = young["dT"][0], young["dS"][0], young["R"][0]
    F.append(p / p.sum(-1, keepdims=True)); dT.append(d); dS.append(sd); R.append(np.where(np.isfinite(r), r, r0)); GM.append([t, round(g, 1), round(float(.5 * e + 1.5 * (1 - e)), 1)])
GM[-1] = g21; GM.append([0, 0, 0]); F.append(V.pnv); dT.append(0 * t0); dS.append(0 * t0); R.append(young["R"][42]); F, dT, dS, R = (np.array(q) for q in (F, dT, dS, R)); R = np.array([V.fill(q, ~np.isfinite(q)) for q in R])
print("global temperature", {q[0]: q[1] for q in GM[::3]}); A = W * 111.195 ** 2 / 1e6; box = (V.LA > 12) & (V.LA < 33) & (V.LO > -18) & (V.LO < 36); print("desert in North Africa, M km2", {t: round(float((F[i, ..., 6] * A)[box].sum()), 1) for i, t in enumerate(T + [0])})
print("forest north of 45, M km2", {t: round(float((F[i, ..., :4].sum(-1) * A)[(V.LA > 45)].sum()), 1) for i, t in enumerate(T + [0])})

col, S1 = V.colours(); mixed = lambda s: np.einsum("yxk,kyxc->yxc", s, col); ref = mixed(V.pnv); forest = V.pnv[..., :4].sum(-1)[..., None]; wild = 1 + (np.clip(ref / np.maximum(S1, 1e-4), .35, 1) - 1) * forest
def gains(s):                                                     # as in vegetation.py
    q = s ** 2; q /= q.sum(-1, keepdims=True); q0 = V.pnv ** 2; q0 = q0 / q0.sum(-1, keepdims=True); m = V.smooth(.05, .5, .5 * np.abs(q - q0).sum(-1)); m = np.maximum(m, V.SAH * np.clip(1.8 * gaussian_filter(m * V.SAH, 3.0, mode=("nearest", "wrap")), 0, 1))[..., None]
    return (S1 * wild * (1 - m) + mixed(q) * m) / np.maximum(S1, 1e-3)
n = len(T); lg = np.array([np.log2(np.clip(gains(F[i]), 1 / 16, 16)) for i in range(n)] + [0 * ref]); lg = gaussian_filter(lg, (0, .5, .5, 0), mode=("nearest", "nearest", "wrap", "nearest")); lg[n - 1] = np.log2(np.clip(young["gain"][0], 1 / 16, 16))
sc = M["land"]["scale"]; enc = lambda v, k: np.clip(np.round((v - sc[k][0]) / sc[k][1]), 0, 255).astype(np.uint8); top, share = F.argmax(-1), F.max(-1)
L = dict(land=enc(lg, "gain"), climate=np.stack([enc(dT, "dT"), enc(dS, "sd"), enc(np.sqrt(np.maximum(R, 0)), "rain")], -1), biome=np.stack([top.astype(np.uint8), enc(share, "share"), 0 * enc(share, "share")], -1))
for k, v in L.items():
    y = np.asarray(Image.open(f"data/{k}.webp").convert("RGB")); v[n - 1] = y[:180, :360]; v[n] = y[42 // 7 * 180:42 // 7 * 180 + 180, 42 % 7 * 360:42 % 7 * 360 + 360]      # 21 ka and today exactly as in the other set
    rows = -(-(n + 1) // 9); im = np.zeros((rows * 180, 9 * 360, 3), np.uint8)
    for i in range(n + 1): im[i // 9 * 180:i // 9 * 180 + 180, i % 9 * 360:i % 9 * 360 + 360] = v[i]
    Image.fromarray(im).save(f"data/old_{k}.webp", lossless=True, quality=90, method=5, exact=True); print(k, os.path.getsize(f"data/old_{k}.webp") // 1000, "kB")
M = json.load(open("data/meta.json")); M["old"]["gmst"] = GM; json.dump(M, open("data/meta.json", "w"))
