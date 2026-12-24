"""Fetch a large file in checked 48 MB pieces, a few at a time, appending to what is already there.
NOAA's server gives no length and sometimes ends a transfer early, which looks like success; each piece's size is checked.
usage: python3 ranges.py <url> <file> <total bytes> [connections]"""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

url, path, total = sys.argv[1], sys.argv[2], int(sys.argv[3]); conns = int(sys.argv[4]) if len(sys.argv) > 4 else 4
have = os.path.getsize(path) if os.path.exists(path) else 0
assert have <= total, "larger than expected: delete it and start again"
P = 48 << 20; jobs = [(a, min(a + P, total)) for a in range(have, total, P)]


def get(j):
    a, b = j
    for _ in range(12):
        r = subprocess.run(["curl", "-fsS", "--connect-timeout", "20", "--speed-limit", "20000", "--speed-time", "30", "-r", f"{a}-{b - 1}", url], capture_output=True)
        if len(r.stdout) == b - a: return r.stdout
    raise SystemExit(f"piece {a}-{b} kept failing: {r.stderr[-200:]}")


with ThreadPoolExecutor(conns) as ex, open(path, "ab") as f:
    for i in range(0, len(jobs), conns):                         # in order, so that the file can always be resumed
        for data in ex.map(get, jobs[i:i + conns]): f.write(data)
        f.flush()
assert os.path.getsize(path) == total; print("ok", path, total)
