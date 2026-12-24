"""One file out of a large remote zip, without fetching the rest.  python -I pipeline/zipget.py URL MEMBER OUT"""
import sys, io, struct, zlib, zipfile, urllib.request as u
url, member, out = sys.argv[1:4]
class R(io.RawIOBase):
    def __init__(s): s.p = 0; s.n = int(u.urlopen(u.Request(url, method="HEAD"), timeout=60).headers["Content-Length"])
    def seekable(s): return True
    def readable(s): return True
    def tell(s): return s.p
    def seek(s, o, w=0): s.p = o + (0, s.p, s.n)[w]; return s.p
    def read(s, k=-1):
        k = min(s.n - s.p if k < 0 else k, s.n - s.p)
        if k <= 0: return b""
        b = get(s.p, k).read(); s.p += len(b); return b
def get(a, k):
    r = u.urlopen(u.Request(url, headers={"Range": f"bytes={a}-{a + k - 1}"}), timeout=60); assert r.status == 206, "the server gives no parts"; return r
i = zipfile.ZipFile(R()).getinfo(member); h = get(i.header_offset, 30).read(); a = i.header_offset + 30 + sum(struct.unpack("<HH", h[26:30]))
assert i.compress_type == 8; z, crc, n, r = zlib.decompressobj(-15), 0, 0, get(a, i.compress_size)
with open(out, "wb") as f:
    while True:
        b = r.read(1 << 20); d = z.decompress(b) if b else z.flush(); f.write(d); crc = zlib.crc32(d, crc); n += len(d)
        if not b: break
assert n == i.file_size and crc == i.CRC, (n, i.file_size); print("ok", out, n)
