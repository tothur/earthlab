"""The app icon: the globe of 21,000 years ago as the site draws it (a 2400 px picture of the page), over the site's timeline.
usage: icon.py globe.png dist offset_y_px   (camera distance in Earth radii, and how far the view is shifted up, in picture pixels)"""
import sys, numpy as np
from PIL import Image
src = Image.open(sys.argv[1]).convert('RGB'); dist, off = float(sys.argv[2]), float(sys.argv[3]); N = src.width
R = np.tan(np.arcsin(1 / (1 + dist))) / np.tan(np.radians(18)) * N / 2                                            # the globe's radius in the picture

def icon(n, scale=1.0, ss=2):
    m = n * ss; u = m / 1024 * scale; y, x = np.mgrid[0:m, 0:m] + .5; cx, cy = m / 2, m / 2 - 30 * u; r = 352 * u
    d = np.hypot(x - cx, y - cy); q = np.clip(np.hypot(x - m * .5, y - m * .30) / (m * .95), 0, 1)[..., None]
    im = np.array([32, 62, 108.]) * (1 - q) ** 1.5 + np.array([5, 9, 18.])                                         # night, a little lighter behind the Earth
    im += np.exp(-np.clip(d - r, 0, None) / (34 * u))[..., None] * np.array([66, 128, 205.]) * .62                  # air
    k = R * 1.004 / r; g = src.resize((round(N / k),) * 2, Image.LANCZOS); gx, gy = round(cx - g.width / 2), round(cy - (N / 2 - off) / k)
    lay = Image.new('RGB', (m, m)); lay.paste(g, (gx, gy)); g = np.asarray(lay, float); g = np.clip((g / 255) ** .90 * 1.07, 0, 1) * 255
    a = np.clip(r - d + .5, 0, 1)[..., None]; im = im * (1 - a) + g * a
    rr, w = 436 * u, 25 * u; th = np.degrees(np.arctan2(x - cx, y - cy)); A, B, T = -62., 62., 22.                 # degrees from straight down: past, today, 2300
    dist_ = lambda t: np.hypot(x - cx - rr * np.sin(np.radians(t)), y - cy - rr * np.cos(np.radians(t)))
    t = np.clip(th, A, B); s = np.where((th > A) & (th < B), np.abs(d - rr), np.minimum(dist_(A), dist_(B)))
    f = np.clip((t - A) / (T - A), 0, 1)[..., None]; h = np.clip((t - T) / (B - T), 0, 1)[..., None]
    past = np.array([52, 112, 176.]) * (1 - f) + np.array([150, 216, 255.]) * f; ahead = np.array([255, 190, 110.]) * (1 - h) + np.array([214, 62, 44.]) * h
    c = np.where((t < T)[..., None], past, ahead); a = np.clip(w - s + .5, 0, 1)[..., None]; im = im * (1 - a) + c * a
    k = dist_(T); im *= 1 - .45 * np.exp(-np.clip(k - 46 * u, 0, None) / (14 * u))[..., None]; a = np.clip(46 * u - k + .5, 0, 1)[..., None]; im = im * (1 - a) + 255 * a
    return Image.fromarray(np.clip(im, 0, 255).astype('uint8')).resize((n, n), Image.LANCZOS)

for name, n, s in [('icon-512', 512, 1), ('icon-192', 192, 1), ('icon-64', 64, 1.02), ('apple-touch-icon', 180, 1), ('icon-maskable-512', 512, .80), ('icon-1024', 1024, 1)]: icon(n, s, 4 if n < 200 else 2).save(f'icons/{name}.png', optimize=True)
for w, h in [(2064, 2752), (2752, 2064)]: Image.new('RGB', (w, h), (4, 7, 12)).quantize(2).save(f'icons/start-{w}x{h}.png', optimize=True)      # iOS shows this until the page is there
