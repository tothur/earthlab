"""Greenland's future thickness, in parts from the Arctic Data Center.  python -I pipeline/grisget.py OUTDIR
gl{year}.npz   GrISLENS deterministic run with warming (Verjans and others 2025, doi:10.18739/A2VX0651F): RCP8.5 to 2100, constant after; on its mesh
pism{rcp}.npz  PISM control runs at 1800 m, their state in the year 3007 (Aschwanden and others 2019, doi:10.18739/A2F76668X)"""
import sys, os, struct, urllib.request as u, concurrent.futures as cf
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from h5get import Remote
out = sys.argv[1]; what = sys.argv[2]
def classic(b):                                                      # header of a netCDF classic file: {variable: (shape, type, begin, record?)}
    p = [8]; T = {1: "i1", 2: "S1", 3: ">i2", 4: ">i4", 5: ">f4", 6: ">f8"}; big = b[3] == 2
    def i4(): v = struct.unpack(">i", b[p[0]:p[0] + 4])[0]; p[0] += 4; return v
    def name(): n = i4(); s = b[p[0]:p[0] + n].decode(); p[0] += (n + 3) // 4 * 4; return s
    def atts():
        o = {}; i4()
        for _ in range(i4()): k = name(); t = i4(); n = i4(); q = n * np.dtype(T[t]).itemsize; o[k] = b[p[0]:p[0] + q]; p[0] += (q + 3) // 4 * 4
        return o
    p[0] = 4; nrec = i4(); i4(); D = [(name(), i4()) for _ in range(i4())]; G = atts(); i4(); V = {}
    for _ in range(i4()):
        k = name(); d = [i4() for _ in range(i4())]; a = atts(); t = i4(); size = i4(); beg = struct.unpack(">q" if big else ">i", b[p[0]:p[0] + (8 if big else 4)])[0]; p[0] += 8 if big else 4
        V[k] = ([D[q] for q in d], T[t], beg, size, a)
    return nrec, V, G
if what == "gl":
    f = Remote("https://arcticdata.io/data/10.18739/A2VX0651F/deterministic_runs/" + sys.argv[3]); nrec, V, G = classic(f.part(0, 1 << 18))
    n = V["x"][0][0][1]; get = lambda k, i=0: np.frombuffer(f.part(V[k][2] + i * 4 * n, 4 * n), V[k][1]).astype("f4"); full = lambda k: np.frombuffer(f.part(V[k][2], V[k][3]), V[k][1]).astype("f8")
    T, vol = full("time"), full("icevolume_trans"); print(sys.argv[3], "years", T[0], T[-1], "volume", vol[0], vol[-1], "loss as volume, m", round(float((vol[0] - vol[-1]) * 0.917 / 3.618e14), 3))
    if len(sys.argv) > 4:
        I = [int(np.argmin(abs(T - float(y)))) for y in sys.argv[4:]]; J = [("x", 0), ("y", 0), ("bed", 0), ("thickness_init", 0), ("mkice_init", 0)] + [(k, i) for i in I for k in ("thickness_trans", "mkice_trans")]
        with cf.ThreadPoolExecutor(4) as ex: R = list(ex.map(lambda j: get(*j), J))
        np.savez_compressed(f"{out}/gl.npz", year=T[I], vol=vol[I], x=R[0], y=R[1], bed=R[2], h0=R[3], m0=R[4], h=np.array(R[5::2]), m=np.array(R[6::2])); print("ok", f.got >> 20, "MB", T[I])
else:
    import h5py
    rcp, uid, size = sys.argv[3:6]; f = Remote("https://arcticdata.io/metacat/d1/mn/v2/object/" + uid); f.n = int(size); d = h5py.File(f, "r"); r = {}
    for k in ("thk", "topg"):
        v = d[k]; ci = [v.id.get_chunk_info(i) for i in range(v.id.get_num_chunks())]; print(k, v.shape, [(c.byte_offset, c.size) for c in ci], flush=True)
        for c in ci:                                                 # fill the cache with the whole pieces at once
            a, z = c.byte_offset // (1 << 18), (c.byte_offset + c.size) // (1 << 18); b = f.part(a << 18, (z - a + 1) << 18)
            for i in range(a, z + 1): f.c[i] = b[(i - a) << 18:(i - a + 1) << 18]
        r[k] = v[0]
    np.savez_compressed(f"{out}/pism{rcp}.npz", x=d["x"][:], y=d["y"][:], **r); print("ok", rcp, f.got >> 20, "MB", r["thk"].max(), (r["thk"] > 10).sum() * 3.24e-3)
