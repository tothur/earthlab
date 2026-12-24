"""A file on a server, read in parts as if it were local (used by grisget.py)."""
import io, urllib.request as u
B = 1 << 18                                                          # bytes a request
class Remote(io.RawIOBase):
    def __init__(s, url): s.url, s.p, s.c, s.got = url, 0, {}, 0; s.n = 1 << 42
    def readable(s): return True
    def seekable(s): return True
    def tell(s): return s.p
    def seek(s, o, w=0): s.p = o + (0, s.p, s.n)[w]; return s.p
    def part(s, a, k):
        for t in range(5):
            try:
                r = u.urlopen(u.Request(s.url, headers={"Range": f"bytes={a}-{a + k - 1}"}), timeout=60); assert r.status == 206, "the server gives no parts"
                b = r.read(); s.got += len(b); return b
            except (OSError, AssertionError):
                if t == 4: raise
    def readinto(s, m):
        k = len(m); a, z = s.p // B, (s.p + k - 1) // B; miss = [i for i in range(a, z + 1) if i not in s.c]
        for i in miss: s.c[i] = s.part(i * B, B)
        b = b"".join(s.c[i] for i in range(a, z + 1))[s.p - a * B:][:k]; m[:len(b)] = b; s.p += len(b); return len(b)
