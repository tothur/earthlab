#!/bin/bash
# Rebuild everything the viewer loads, from raw/ (see fetch.sh).  About 20 GB of memory; steps that do not depend on each
# other run side by side.  PY: a Python with numpy, scipy, numba, netCDF4 and pillow.
set -e; cd "$(dirname "$0")/.."; PY=${PY:-../chicxulub/.venv/bin/python}
$PY pipeline/coarse.py
$PY pipeline/prep.py bed & a=$!; $PY pipeline/prep.py surface & b=$!; wait $a; wait $b
$PY pipeline/prep.py flood
$PY pipeline/tiles.py heights
$PY pipeline/tiles.py ice & a=$!; $PY pipeline/tiles.py colour & b=$!; wait $a; wait $b
$PY pipeline/margins.py; $PY pipeline/alps.py; $PY pipeline/glaciers.py
$PY -W ignore pipeline/south.py; $PY -I -c 'import sys; from PIL import Image; import numpy as np; Image.MAX_IMAGE_PIXELS = None; np.save("raw/work/lima.npy", np.asarray(Image.open(sys.argv[1]).convert("RGB")))' raw/lima/jp2_100pct/*.jp2; $PY pipeline/lima.py
for k in sites natural sahara; do $PY -W ignore pipeline/evidence.py $k & done; wait
$PY -W ignore pipeline/vegetation.py
$PY pipeline/first.py & a=$!; $PY pipeline/future.py & b=$!; wait $a; wait $b
$PY -W ignore pipeline/old.py; $PY -W ignore pipeline/old_land.py      # 191,000 to 21,000 years ago, from fetch_old.sh
$PY pipeline/check.py; $PY tests/test_future.py; $PY tests/test_old.py
