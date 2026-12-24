"""flood() against a plain heap version on small random terrains (wraps in longitude, eight neighbours)."""
import heapq, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
from flood import flood
from scipy.ndimage import gaussian_filter


def plain(h, L0, L1, sy, sx):
    ny, nx = h.shape; F = np.full(h.shape, 32767, np.int16); F[sy, sx] = L0; q = [(L0, sy, sx)]
    while q:
        l, y, x = heapq.heappop(q)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                yy, xx = y + dy, (x + dx) % nx
                if 0 <= yy < ny and F[yy, xx] == 32767 and h[yy, xx] <= L1:
                    F[yy, xx] = max(l, h[yy, xx]); heapq.heappush(q, (int(F[yy, xx]), yy, xx))
    return F


for seed in range(12):
    r = np.random.default_rng(seed); h = gaussian_filter(r.standard_normal((90, 160)), 1 + seed % 4, mode=("nearest", "wrap"))
    h = (h / h.std() * 200 - 60).astype(np.int16); y, x = np.unravel_index(h.argmin(), h.shape)
    F = np.full(h.shape, 32767, np.int16); flood(h, F, -300, 60, int(y), int(x))
    assert (F == plain(h, -300, 60, int(y), int(x))).all(), seed
print("flood: 12 terrains identical to the plain version")
