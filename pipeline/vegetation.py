"""Vegetation of the past as shares of eight biomes on 1 degree cells, every 500 years since 21 ka.

Raw climate models match pollen worse than simply leaving today's natural vegetation in place, so:
 1. start from the mapped natural vegetation of today (Ramankutty & Foley 1999, revised; via Li et al. 2026, 5 arc minutes);
 2. let models vote only for CHANGES (Beyer 2020 everywhere, the six runs of Li et al. 2026 near the grid cells they are published for): a model that has the same biome then and
    now votes for today's natural vegetation, otherwise for the biome it changes to;
 3. North Africa: bare ground of a HadCM3 run with a green Sahara (Hopcroft & Valdes 2022) instead of those votes;
 4. pull the shares towards what pollen shows at sites nearby (Li et al. 2026, LegacyPollen 2.0).
`python pipeline/vegetation.py test` hides pollen sites in turn and scores the map against them."""
import sys, glob, json, numpy as np, netCDF4 as nc
from scipy.ndimage import distance_transform_edt, gaussian_filter
NX, NY = 360, 180; TIMES = [21 - 0.5 * i for i in range(43)]
lon, lat = -179.5 + np.arange(NX), 89.5 - np.arange(NY); LO, LA = np.meshgrid(lon, lat)
NAMES = ["Tropical forest", "Warm-temperate forest", "Temperate forest", "Boreal forest", "Savanna and dry woodland", "Grassland and dry shrubland", "Desert", "Tundra"]
BIOME4 = np.array([0, 1, 1, 1, 3, 3, 2, 3, 4, 4, 4, 4, 5, 6, 6, 5, 5, 5, 4, 6, 6, 7, 8, 8, 8, 8, 8, 7, 0])
unit = lambda la, lo: np.stack([np.cos(np.radians(la)) * np.cos(np.radians(lo)), np.cos(np.radians(la)) * np.sin(np.radians(lo)), np.sin(np.radians(la))], -1)


def fill(c, bad):
    i = distance_transform_edt(np.concatenate([bad] * 3, 1), return_distances=False, return_indices=True)[:, :, NX:2 * NX]
    return c[i[0], i[1] % NX]


def shares(c, f):                                                   # share of each biome among the f x f fine cells of a 1 degree cell; cells without land: nearest
    s = np.stack([(c == k).reshape(NY, f, NX, f).mean((1, 3)) for k in range(1, 9)], -1); n = s.sum(-1); s = s / np.maximum(n, 1e-9)[..., None]
    return fill(s, n < 0.02)


pnv = shares(np.load("raw/work/pnv.npy"), 12)
d = nc.Dataset("raw/beyer/annual.nc"); BT = -np.array(d["time"][:]) / 1000.0
def beyer(t):
    i = int(np.argmin(np.abs(BT - t))); b = np.ma.filled(d["biome"][i], 0).astype(int); T = np.ma.filled(d["bio01"][i], 0.0)
    c = BIOME4[b]; c[(b == 27) & (T < 5)] = 8; c[(b == 13) & (np.ma.filled(d["bio12"][i], 0.0) > 1000)] = 5      # "dry shrubland" under a metre of rain and more: open woodland
    o = np.zeros((360, 720), int); o[60 - 60:300] = c[::-1]; return shares(o, 2)
li = nc.Dataset(glob.glob("raw/pollen/x/Biomization/06*.nc")[0]); LLA, LLO = np.array(li["lat"][:]), np.array(li["lon"][:])
LX = unit(*np.meshgrid(LLA, LLO, indexing="ij")); XG = unit(LA, LO)
def runs(t, reach=250.0):
    """The six runs are published only for grid cells (3.75 degrees) that have pollen: they vote near those cells and nowhere else.
    Returns the sum of votes for a new biome, the votes for "as today", and how near the closest cell is (0..1)."""
    A, K, N = np.zeros((NY * NX, 8)), np.zeros(NY * NX), np.zeros(NY * NX); X = XG.reshape(-1, 3)
    for m in MODELS:
        a, a0 = (np.nan_to_num(np.ma.filled(li[m][int(round(k * 2))].astype(float), 0)).astype(int) for k in (t, 0)); ok = (a > 0) & (a < 9) & (a0 > 0) & (a0 < 9)
        g = np.exp(-.5 * (np.arccos(np.clip(X @ LX[ok].T, -1, 1)) * 6371 / reach) ** 2); W = g.sum(1); n = g.max(1) / np.maximum(W, 1e-12); same = a[ok] == a0[ok]
        A += (g @ (np.eye(8)[a[ok] - 1] * ~same[:, None])) * n[:, None]; K += (g @ same.astype(float)) * n; N += g.max(1)
    return A.reshape(NY, NX, 8), K.reshape(NY, NX), N.reshape(NY, NX)
MODELS = ["MPI-ESM_GLAC1D", "MPI-ESM_ICE6G", "CLIMBER-X_GLAC1D", "CLIMBER-X_ICE6G", "TRACE-21K-I_ICE5G", "TRACE-21K-II_ICE5G"]


def change(s, s0):                                                  # today's natural vegetation, minus what the model loses, plus what it gains
    lost = np.clip(s0 - s, 0, None); gain = np.clip(s - s0, 0, None); m = np.clip(gain.sum(-1), 0, 1)[..., None]
    keep = 1 - np.where(s0 > 1e-6, lost / np.maximum(s0, 1e-6), 0); q = pnv * np.where(s0 > 1e-6, keep, 1 - m); g = gain * 1.0; free = 1 - q.sum(-1, keepdims=True)
    return np.where(m > 1e-6, q + g / np.maximum(g.sum(-1, keepdims=True), 1e-6) * free, pnv)


# North Africa: vegetated share of the ground, HadCM3; before 10 ka the run has not begun: see ONSET
bare = np.load("raw/work/sahara_bare.npy")                          # 100-year means from 10 ka to 0
HLA, HLO = np.arange(90, -91, -2.5), np.arange(96) * 3.75
def had(t):
    n = bare.shape[0]; c = np.clip(int(round((10 - min(t, 9.75)) * 10)), 2, n - 3); w = np.nanmean(bare[c - 2:c + 3], 0)
    b = np.isnan(w); i = distance_transform_edt(np.concatenate([b] * 3, 1), return_distances=False, return_indices=True)[:, :, 96:192]; w = w[i[0], i[1] % 96]
    y = (90 - lat) / 2.5; x = (lon % 360) / 3.75; y0 = np.clip(np.floor(y).astype(int), 0, 71); x0 = np.floor(x).astype(int); fy, fx = (y - y0)[:, None], (x - x0)[None]
    return (w[y0][:, x0 % 96] * (1 - fx) + w[y0][:, (x0 + 1) % 96] * fx) * (1 - fy) + (w[y0 + 1][:, x0 % 96] * (1 - fx) + w[y0 + 1][:, (x0 + 1) % 96] * fx) * fy
ONSET = ([0, 11.0, 11.7, 12.2, 12.9, 13.3, 14.5, 15.0, 30], [1, 1, .7, .35, .35, .6, .6, 0, 0])   # share of the 10 ka greening before the run begins (timing after lake and dust records)
smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
SAH = smooth(9, 13, LA) * (1 - smooth(31, 34, LA)) * smooth(-20, -18, LO) * (1 - smooth(34, 38, LO))
def sahara(t):
    v0, v = np.clip(1 - had(0.3), 0, 1), np.clip(1 - had(t), 0, 1); on = float(np.interp(t, *ONSET)); up = np.clip((v - v0) / np.maximum(1 - v0, .05), 0, 1) * on
    s = pnv.copy(); de = s[..., 6] * up; s[..., 6] -= de                                              # desert that turned green: grassland where cover is thin, savanna where dense
    g = smooth(.35, .85, v); s[..., 4] += de * g; s[..., 5] += de * (1 - g); st = s[..., 5] * up * smooth(.6, .95, v) * (pnv[..., 5] > 0); st = np.minimum(st, pnv[..., 5] * up); s[..., 5] -= st; s[..., 4] += st
    return s


TRUST = 0.7                                                         # weight of the models against "as today"; with REACH and PULL chosen on hidden sites
REACH, STEP, PULL = 300.0, 500.0, 3.0                               # km; m of height that count like one REACH; weight of many sites against the models (a single one: half)
def prior(t):
    if t == 0: return pnv
    b = change(beyer(t) if t == int(t) else (beyer(np.floor(t)) + beyer(np.ceil(t))) / 2, beyer(0)); A, K, N = runs(t)
    p = TRUST * (b + A + K[..., None] * pnv) / (1 + N)[..., None] + (1 - TRUST) * pnv; return p * (1 - SAH[..., None]) + sahara(t) * SAH[..., None]


z = np.load("raw/work/sites.npz"); SLA, SLO, SID, REC = z["lat"], z["lon"], z["ids"], z["rec"]
_z = np.load("raw/work/surf60.npy", mmap_mode="r"); _f = _z.shape[0] // NY; EL = np.stack([np.maximum(np.asarray(_z[y * _f:(y + 1) * _f:4, ::4], np.float32), 0).reshape(-1, NX, _f // 4).mean((0, 2)) for y in range(NY)])
_g = EL[np.clip((90 - SLA).astype(int), 0, 179), np.clip((SLO + 180).astype(int), 0, 359)]; SEL = np.where(np.isfinite(z["elev"]) & (np.abs(z["elev"]) < 6000), z["elev"], _g)
P0 = pnv[np.clip((90 - SLA).astype(int), 0, 179), np.clip((SLO + 180).astype(int), 0, 359)]
def votes(t):                                                       # sites with pollen at this time: index, biome (1..8)
    r = REC[(np.abs(REC[:, 1] - t) < .01) & np.isfinite(REC[:, 2])]; return np.searchsorted(SID, r[:, 0]), r[:, 2].astype(int)


RECENT = np.zeros(len(SLA), int)                                     # a site's own biome in the last 1,000 years, where it has one
for _t in (1, 0.5, 0): _i, _b = votes(_t); RECENT[_i] = _b


def fuse(p, now, xyz, el, t, skip=None, reach=REACH, step=STEP, w=PULL):
    """p, now: shares then (models) and today at the points xyz.  Each site pulls by a Gaussian of its distance on the ground
    and in height (alpine tundra says little about the plain below): towards its biome if that
    differs from its own recent one, otherwise towards "as today".  (Pollen and the map of today already disagree at a fifth of the sites.)"""
    i, b = votes(t)
    if skip is not None: k = ~skip[i]; i, b = i[k], b[k]
    same = (RECENT[i] == b) | ((RECENT[i] == 0) & (P0[i].argmax(-1) + 1 == b))      # no recent sample: today's map at the site instead
    T = unit(SLA[i], SLO[i]); o = np.eye(8)[b - 1]; o[same] = 0
    X = xyz.reshape(-1, 3); E = el.reshape(-1); W = np.zeros(len(X)); A = np.zeros((len(X), 8)); q = now.reshape(-1, 8)
    for s in range(0, len(X), 4000):
        g = np.exp(-.5 * (np.arccos(np.clip(X[s:s + 4000] @ T.T, -1, 1)) * 6371 / reach) ** 2 - .5 * ((E[s:s + 4000, None] - SEL[i][None]) / step) ** 2); g[g < .01] = 0
        W[s:s + 4000] = g.sum(1); A[s:s + 4000] = g @ o + (g @ same.astype(float))[:, None] * q[s:s + 4000]
    u = w / (1 + W); return ((p.reshape(-1, 8) + u[:, None] * A) / (1 + u * W)[:, None]).reshape(p.shape), W.reshape(p.shape[:-1])


def test():
    """Hide the pollen sites in whole 5 degree blocks and score the map there.  Only sites whose recent pollen agrees with today's map of
    natural vegetation, so that a difference in the past is a change and not an old disagreement."""
    cell = np.floor(SLA / 5).astype(int) * 1000 + np.floor(SLO / 5).astype(int); u = np.unique(cell); f = dict(zip(u, np.random.default_rng(1).integers(0, 5, len(u)))); fold = np.array([f[c] for c in cell])
    X = unit(SLA, SLO); y, x = np.clip((90 - SLA).astype(int), 0, 179), np.clip((SLO + 180).astype(int), 0, 359); m0 = P0.argmax(-1) + 1; out = []; AF = (SLA > 12) & (SLA < 32) & (SLO > -19) & (SLO < 60)
    print("right about the site / about those that changed, %\n ka sites changed | nothing changes | models only | this map || N Africa and Arabia, all sites, same biome as the pollen: sites, today's map, models, this map")
    for t in (1, 3, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 21):
        i, b = votes(t); p = prior(t)[y, x]; o = np.zeros((len(SLA), 8))
        for k in range(5): o[fold == k] = fuse(p[fold == k], P0[fold == k], X[fold == k], SEL[fold == k], t, skip=fold == k)[0]
        n = AF[i]; af = [int(n.sum())] + [round(100 * float((s[i[n]].argmax(-1) + 1 == b[n]).mean())) if n.any() else None for s in (P0, p, o)]
        k = RECENT[i] == m0[i]; i, b = i[k], b[k]; ch = b != m0[i]; ok = lambda s: [round(100 * float(q.mean())) for q in (lambda a: (a == b, (a == b)[ch]))(s[i].argmax(-1) + 1)]
        out.append(dict(ka=t, n=len(i), changed=round(100 * float(ch.mean())), same=ok(P0)[0], models=ok(p), map=ok(o), africa=af)); q = out[-1]; print(f"{t:3} {q['n']:5} {q['changed']:4}% | {q['same']:3} | {q['models']} | {q['map']} || {af}")
    return out


# ---- colours: what each biome looks like from space today, in the region ----
def linear(c): c = c / 255.0; return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
def colours():
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None; c = np.asarray(Image.open("raw/bluemarble/july.jpg").convert("RGB")); out = np.zeros((2160, 4320, 3), np.float32)
    for y in range(0, 2160, 60): out[y:y + 60] = linear(c[y * 5:(y + 60) * 5].astype(np.float32)).reshape(60, 5, 4320, 5, 3).mean((1, 3))
    b = np.load("raw/work/pnv.npy"); L = out.mean(-1); wet = (out[..., 2] > out[..., 0] * 1.15) & (L < .06); agg = lambda a: a.reshape(NY, 12, NX, 12, *a.shape[2:]).mean((1, 3)); smoothg = lambda a, s: gaussian_filter(a, (s, s) + (0,) * (a.ndim - 2), mode=("nearest", "wrap") + ("nearest",) * (a.ndim - 2), truncate=3)
    land = (b > 0) & ~wet; S1 = agg(out * land[..., None]) / np.maximum(agg(land * 1.0), 1e-6)[..., None]; S1 = fill(S1, agg(land * 1.0) < .02); col = np.zeros((8, NY, NX, 3))
    for k in range(1, 9):
        w = ((b == k) & ~wet & ((L < .30) | (k == 7))).astype(np.float32)
        for _ in range(3 if k <= 4 else 2 if k == 5 else 1 if k == 6 else 0):      # fields, towns and grazed ground are brighter than the trees and grass: keep the darker part
            m = smoothg(agg(L * w), 4) / np.maximum(smoothg(agg(w), 4), 1e-6); w = w * (L <= np.kron(np.where(m > 0, m, 1), np.ones((12, 12))) * 1.02)
        num, den = agg(out * w[..., None]), agg(w); left = np.ones((NY, NX)); g = num.sum((0, 1)) / den.sum()
        for sg in (4, 9, 20):                                        # the nearest region that has this biome, else ever wider, else the world
            d = smoothg(den, sg); u = left * np.clip(d / .03, 0, 1); col[k - 1] += u[..., None] * smoothg(num, sg) / np.maximum(d, 1e-9)[..., None]; left -= u
        col[k - 1] += left[..., None] * g; print(NAMES[k - 1], "mean colour (sRGB)", np.round(255 * np.clip(g, 0, 1) ** (1 / 2.2)).astype(int))
    return col, S1


def main():
    from PIL import Image
    from scipy.interpolate import RegularGridInterpolator
    ok = test(); XYZ = unit(LA, LO); F, W = [], []
    for t in TIMES:
        f, w = (pnv, fuse(pnv, pnv, XYZ, EL, 0)[1]) if t == 0 else fuse(prior(t), pnv, XYZ, EL, t); F.append(f); W.append(w)
    F = np.array(F); G = F.copy(); G[1:-1] = .25 * F[:-2] + .5 * F[1:-1] + .25 * F[2:]; F = G; F /= F.sum(-1, keepdims=True); W = np.array(W)
    col, S1 = colours(); mixed = lambda s: np.einsum("yxk,kyxc->yxc", s, col); ref = mixed(pnv); forest = pnv[..., :4].sum(-1)[..., None]
    wild = 1 + (np.clip(ref / np.maximum(S1, 1e-4), .35, 1) - 1) * forest                                     # past forest where today's picture shows fields
    # shares are chances rather than areas: square them so the likelier biome shows, instead of a mix of all.  Where the biome has changed the
    # target is that biome's colour, elsewhere today's own colour; the satellite picture keeps the detail within a cell
    def gains(s, t):
        if t == 0: return np.ones_like(ref)
        q = s ** 2; q /= q.sum(-1, keepdims=True); q0 = pnv ** 2; q0 = q0 / q0.sum(-1, keepdims=True); m = smooth(.05, .5, .5 * np.abs(q - q0).sum(-1))
        m = np.maximum(m, SAH * np.clip(1.8 * gaussian_filter(m * SAH, 3.0, mode=("nearest", "wrap")), 0, 1))[..., None]      # the Sahel was greener too when the desert north of it was grass
        return (S1 * wild * (1 - m) + mixed(q) * m) / np.maximum(S1, 1e-3)
    gain = np.array([gains(F[i], t) for i, t in enumerate(TIMES)])
    lg = np.log2(np.clip(gain, 1 / 16, 16)); lg = gaussian_filter(lg, (0, .5, .5, 0), mode=("nearest", "nearest", "wrap", "nearest")); print("gain, log2: range", lg.min(), lg.max(), "share at the limit", [round(float((np.abs(np.log2(gain[i])) > 3.99).mean()), 4) for i in (0, 14, 24)])
    # temperature: LGMR, difference from its last bin (0-200 years ago); spread of the difference from both spreads, taken as independent
    d = nc.Dataset("raw/lgmr/sat.nc"); age = np.array(d["age"][:]) / 1000; a, sd = (np.concatenate([np.array(d[v][:]), np.array(d[v][:, :, :1])], 2) for v in ("sat", "sat_std")); xs = np.append(np.array(d["lon"][:]), 360.0); ys = np.array(d["lat"][:]); q = (LA, LO % 360)
    def at(v, t): i = np.clip(np.searchsorted(age, t) - 1, 0, len(age) - 2); f = np.clip((t - age[i]) / (age[i + 1] - age[i]), 0, 1); return RegularGridInterpolator((ys, xs), v[i] * (1 - f) + v[i + 1] * f)(q)
    dT = np.array([at(a, t) - at(a, 0) for t in TIMES]); dS = np.array([np.sqrt(at(sd, t) ** 2 + at(sd, 0) ** 2) for t in TIMES]); dT[-1] = 0; dS[-1] = 0; print("dT", dT.min(), dT.max(), "sd", dS.max())
    g = nc.Dataset("raw/lgmr/gmst.nc"); gm, gs = np.array(g["gmst"][:]), np.array(g["gmst_std"][:]); GM = [[t, round(float(np.interp(t, age, gm) - gm[0]), 2), round(float(np.hypot(np.interp(t, age, gs), gs[0])), 2)] for t in TIMES]; GM[-1][1:] = [0, 0]
    # rain: Beyer 2020, every 1,000 years
    def rain(t):
        r = lambda k: np.ma.filled(e["bio12"][int(np.argmin(np.abs(BT - k)))], np.nan)[::-1]
        e = globals()["d"]; v = (r(np.floor(t)) + r(np.ceil(t))) / 2; o = np.full((360, 720), np.nan); o[60 - 60:300] = v; o = o.reshape(NY, 2, NX, 2); n = np.isfinite(o).sum((1, 3)); m = np.nansum(o, (1, 3)) / np.maximum(n, 1); return fill(m, n == 0)
    R = np.array([rain(t) for t in TIMES]); enc = lambda v, off, st: np.clip(np.round((v - off) / st), 0, 255).astype(np.uint8)
    top = F.argmax(-1); share = F.max(-1); sc = dict(gain=[-127 * 8 / 255, 8 / 255], dT=[-57.0, .25], sd=[0.0, .05], rain=[0.0, .35], share=[0.0, 1 / 255], pollen=[0.0, 1 / 40])
    P = [enc(lg, *sc["gain"]), np.stack([enc(dT, *sc["dT"]), enc(dS, *sc["sd"]), enc(np.sqrt(np.maximum(R, 0)), *sc["rain"])], -1), np.stack([top.astype(np.uint8), enc(share, *sc["share"]), enc(W, *sc["pollen"])], -1)]
    for name, v in zip(("land", "climate", "biome"), P):
        img = np.zeros((7 * NY, 7 * NX, 3), np.uint8)
        for i in range(43): img[i // 7 * NY:(i // 7 + 1) * NY, i % 7 * NX:(i % 7 + 1) * NX] = v[i]
        Image.fromarray(img).save(f"data/{name}.webp", lossless=True, quality=90, method=5, exact=True); print(name, __import__("os").path.getsize(f"data/{name}.webp") // 1000, "kB")
    ser = {}
    for r in REC:
        if np.isfinite(r[2]): ser.setdefault(int(r[0]), ["0"] * 43)[42 - int(round(r[1] * 2))] = str(int(r[2]))
    js = [[round(float(SLA[k]), 3), round(float(SLO[k]), 3), str(z["name"][k]), "".join(ser[int(i)])] for k, i in enumerate(SID) if int(i) in ser]; json.dump(js, open("data/pollen.json", "w"), ensure_ascii=False, separators=(",", ":")); print(len(js), "sites", sum(len(j[3]) - j[3].count("0") for j in js), "samples")
    meta = json.load(open("data/meta.json")); meta["land"] = dict(cols=7, rows=7, nx=NX, ny=NY, scale=sc, biomes=NAMES, gmst=GM, test=ok); json.dump(meta, open("data/meta.json", "w")); np.savez("raw/work/veg.npz", F=F.astype("f4"), W=W, gain=gain.astype("f4"), dT=dT, dS=dS, R=R)
    A = np.cos(np.radians(LA)) * 111.195 ** 2 / 1e6; print("green Sahara check: desert, M km2, 12-33N 18W-36E", {t: round(float((F[i, ..., 6] * A)[(LA > 12) & (LA < 33) & (LO > -18) & (LO < 36)].sum()), 1) for i, t in enumerate(TIMES) if t in (0, 3, 5, 6, 7, 9, 10, 12, 14, 18, 21)}); print("global temperature", GM[::4])


if __name__ == "__main__": test() if "test" in sys.argv else main()
