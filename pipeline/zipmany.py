"""Several files out of one remote zip, its directory read once, slowly enough for servers that limit requests.
python -I pipeline/zipmany.py URL DIR MEMBER=NAME ..."""
import io, os, sys, struct, time, urllib.error, urllib.request as u, zipfile, zlib
url, out, *want = sys.argv[1:]
def get(a, k):
    for n in range(9):
        try:
            with u.urlopen(u.Request(url, headers={"Range": f"bytes={a}-{a + k - 1}"}), timeout=60) as r: assert r.status == 206; return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or n == 8: raise
            w = e.headers.get("Retry-After"); time.sleep(min(int(w) if w and w.isdigit() else 10 * (n + 1), 90))
def size():
    for n in range(9):
        try:
            with u.urlopen(u.Request(url, headers={"Range": "bytes=0-0"}), timeout=60) as r: return int(r.headers["Content-Range"].split("/")[1])
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or n == 8: raise
            w = e.headers.get("Retry-After"); time.sleep(min(int(w) if w and w.isdigit() else 10 * (n + 1), 90))
N = size(); T0 = max(0, N - (1 << 20)); tail = get(T0, N - T0)            # the directory sits at the end
class F(io.RawIOBase):
    p = 0
    def seekable(s): return True
    def readable(s): return True
    def tell(s): return s.p
    def seek(s, o, w=0): s.p = o + (0, s.p, N)[w]; return s.p
    def read(s, k=-1): k = N - s.p if k < 0 else min(k, N - s.p); b = tail[s.p - T0:s.p - T0 + k] if s.p >= T0 else get(s.p, k); s.p += k; return b
z = zipfile.ZipFile(F())
for w in want:
    m, name = w.split("="); f = os.path.join(out, name); i = z.getinfo(m)
    if os.path.exists(f) and os.path.getsize(f) == i.file_size: print("have", f); continue
    b = get(i.header_offset, 30 + 400 + i.compress_size); o = 30 + sum(struct.unpack("<HH", b[26:30])); b = b[o:o + i.compress_size]; d = zlib.decompress(b, -15) if i.compress_type == 8 else b
    assert len(d) == i.file_size and zlib.crc32(d) == i.CRC, m; open(f, "wb").write(d); print("ok", f, len(d), flush=True); time.sleep(1)
