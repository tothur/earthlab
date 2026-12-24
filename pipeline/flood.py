"""The level at which a rising ocean first reaches each cell: a priority flood with one bucket per level."""
import numba as nb
import numpy as np


@nb.njit(cache=True)
def flood(h, F, L0, L1, sy, sx):
    ny, nx = h.shape
    n = ny * nx
    nxt = np.full(n, 0xFFFFFFFF, np.uint32); head = np.full(L1 - L0 + 1, 0xFFFFFFFF, np.uint32)
    cap = 1 << 26; stack = np.empty(cap, np.uint32); sp = 1
    stack[0] = sy * nx + sx; F[sy, sx] = L0; done = 1
    for L in range(L0, L1 + 1):
        c = head[L - L0]
        while c != 0xFFFFFFFF or sp > 0:
            if sp == 0:
                stack[0] = c; sp = 1; c = nxt[c]
            while sp > 0:
                sp -= 1; k = np.int64(stack[sp]); y = k // nx; x = k - y * nx
                for dy in (-1, 0, 1):
                    yy = y + dy
                    if yy < 0 or yy >= ny: continue
                    for dx in (-1, 0, 1):
                        xx = x + dx
                        if xx < 0: xx += nx
                        elif xx >= nx: xx -= nx
                        if F[yy, xx] != 32767: continue
                        hh = h[yy, xx]
                        if hh > L1: continue
                        kk = np.uint32(yy * nx + xx); done += 1
                        if hh <= L:
                            F[yy, xx] = L
                            if sp == cap:
                                s2 = np.empty(cap * 2, np.uint32); s2[:cap] = stack; stack = s2; cap *= 2
                            stack[sp] = kk; sp += 1
                        else:
                            F[yy, xx] = hh; nxt[kk] = head[hh - L0]; head[hh - L0] = kk
    return done
