"""Members of a remote tar whose names hold one of the given texts, without the rest.  python -I pipeline/target.py URL DIR TEXT..."""
import os, sys, time, urllib.error, urllib.request as u
url, out, *want = sys.argv[1:]
def get(a, k):
    for n in range(9):                                                # servers that limit requests: wait and ask again
        try:
            with u.urlopen(u.Request(url, headers={"Range": f"bytes={a}-{a + k - 1}"}), timeout=60) as r: assert r.status == 206; return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or n == 8: raise
            time.sleep(10 * (n + 1))
p = 0; have = [f for f in os.listdir(out) if not f.endswith(".part")] if os.path.isdir(out) else []
if all(any(w in f for f in have) for w in want): print("have", len(have), "files in", out); sys.exit()
while True:
    h = get(p, 512)
    if not h.strip(b"\0"): break
    n = os.path.basename(h[:100].rstrip(b"\0").decode()); s = int(h[124:136].rstrip(b"\0 ") or b"0", 8); f = os.path.join(out, n)
    if n and any(w in n for w in want) and not (os.path.exists(f) and os.path.getsize(f) == s):
        with open(f + ".part", "wb") as o:
            for a in range(0, s, 8 << 20): o.write(get(p + 512 + a, min(8 << 20, s - a)))
        os.rename(f + ".part", f); print("ok", f, s, flush=True)
    p += 512 + (s + 511) // 512 * 512
