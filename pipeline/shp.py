"""A small reader for polygon shapefiles (no GDAL needed): yields (attributes, rings) with rings as (n, 2) lon/lat arrays."""
import struct
import numpy as np


def table(path):
    b = open(path, "rb").read(); n, head, size = struct.unpack("<IHH", b[4:12]); cols, p, off = [], 32, 1
    while b[p] != 0x0D:
        name = b[p:p + 11].split(b"\0")[0].decode("latin1"); w = b[p + 16]; cols.append((name, off, w)); off += w; p += 32
    enc = "utf-8"
    for i in range(n):
        r = b[head + i * size:head + (i + 1) * size]; yield {c: r[o:o + w].decode(enc, "replace").strip(" \0") for c, o, w in cols}


def shapes(path):
    b = open(path, "rb").read(); p = 100
    while p < len(b):
        ln = struct.unpack(">i", b[p + 4:p + 8])[0] * 2; q = p + 8; t = struct.unpack("<i", b[q:q + 4])[0]
        if t in (5, 15, 25):
            np_, nv = struct.unpack("<ii", b[q + 36:q + 44]); part = list(struct.unpack(f"<{np_}i", b[q + 44:q + 44 + 4 * np_])) + [nv]
            xy = np.frombuffer(b, "<f8", nv * 2, q + 44 + 4 * np_).reshape(-1, 2); yield [xy[part[i]:part[i + 1]] for i in range(np_)]
        else: yield []
        p = q + ln


def read(path):
    """path without its extension"""
    return zip(table(path + ".dbf"), shapes(path + ".shp"))
