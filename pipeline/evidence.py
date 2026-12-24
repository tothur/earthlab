"""The published tables -> the arrays pipeline/vegetation.py reads (raw/work/).  Run: python pipeline/evidence.py sites|natural|sahara

sites    pollen sites and their biome every 500 years (Li et al. 2026, Biomization, table 4).  Its columns "Longitude" and "Latitude"
         carry each other's name; checked here against the site table of the Supplementary data.
natural  today's potential natural vegetation, 5 arc minutes (Li et al. 2026, table 7, after Ramankutty & Foley 1999)
sahara   bare ground, 100-year means of the HadCM3 run (Hopcroft & Valdes 2022, in Ellsworth et al. 2026)"""
import sys, re, zipfile, numpy as np
from xml.etree import ElementTree as E
N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RECORDS = "raw/pollen/x/Biomization/04-Supplementary-Data4-Reconstructed and simulated megabiome for record.xlsx"
NATURAL = "raw/pollen/x/Supplementary data/07-Supplementary-Data7-Modern potential natural biome globally.xlsx"


def rows(p,i=1,limit=None):
    z=zipfile.ZipFile(p); ss=[]
    if 'xl/sharedStrings.xml' in z.namelist(): ss=[''.join(t.text or '' for t in si.iter(N+'t')) for si in E.fromstring(z.read('xl/sharedStrings.xml')).iter(N+'si')]
    n=0
    for ev,r in E.iterparse(z.open(f'xl/worksheets/sheet{i}.xml')):
        if r.tag!=N+'row': continue
        o={}
        for c in r.iter(N+'c'):
            k=re.match('[A-Z]+',c.get('r')).group(); j=0
            for ch in k: j=j*26+ord(ch)-64
            v=c.find(N+'v'); t=c.get('t'); x=None
            if t=='inlineStr': x=''.join(q.text or '' for q in c.iter(N+'t'))
            elif v is not None: x=ss[int(v.text)] if t=='s' else v.text
            o[j-1]=x
        yield [o.get(k) for k in range(max(o)+1)] if o else []
        r.clear(); n+=1
        if limit and n>=limit: return


num = lambda v: float(v) if v not in (None, "NA", "") else np.nan
def sites():
    meta, R, sup = {}, [], {}
    for i, r in enumerate(rows(RECORDS, 1)):
        if i and r and r[0] is not None: meta[int(r[0])] = r[1:6]; R.append([num(r[0]), num(r[6])] + [num(v) for v in (r[7:15] + [None] * 8)[:8]])
    for i, r in enumerate(rows(NATURAL, 3)):
        if i: sup[int(r[0])] = (num(r[2]), num(r[3]))
    ids = sorted(meta); la, lo = (np.array([num(meta[k][j]) for k in ids]) for j in (1, 2)); both = [i for i, k in enumerate(ids) if k in sup]
    q = np.array([sup[ids[i]] for i in both]); assert np.abs(np.stack([la[both], lo[both]], 1) - q).max() < .01, "latitude and longitude do not match the other table"
    np.savez("raw/work/sites.npz", ids=ids, lat=la, lon=lo, elev=[num(meta[k][3]) for k in ids], name=np.array([str(meta[k][0]) for k in ids]), rec=np.array(R)); print(len(ids), "sites,", len(both), "checked,", int(np.isfinite(np.array(R)[:, 2]).sum()), "samples")


def natural():
    g = np.zeros((2160, 4320), np.uint8)
    for s in (1, 5):
        for i, r in enumerate(rows(NATURAL, s)):
            if i and r and r[2] not in (None, "NA"): g[int((90 - float(r[0])) * 12), min(int((float(r[1]) + 180) * 12), 4319)] = int(float(r[2]))
    np.save("raw/work/pnv.npy", g); print(int((g > 0).sum()), "cells")


def century(a):
    import netCDF4 as nc
    v = nc.Dataset("raw/sahara/pft.nc")["fracPFTs_mm_srf"]; return np.nanmean(np.ma.filled(v[a:a + 1200].astype("f8"), np.nan), 0)


def sahara():
    import warnings; from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(6) as p: a = np.array(list(p.map(century, range(0, 120000, 1200))), "f4")
    np.save("raw/work/sahara_bare.npy", a); print(a.shape)


if __name__ == "__main__": {"sites": sites, "natural": natural, "sahara": sahara}[sys.argv[1]]()
