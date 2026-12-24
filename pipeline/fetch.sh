#!/bin/bash
# Download the raw inputs (~4 GB) into earthlab/raw. Resumes partial files; safe to run again.
cd "$(dirname "$0")/../raw" || exit 1
mkdir -p ice7g etopo bluemarble alps glacimontis nadi dated icenadi
Z=https://zenodo.org/api/records
N=https://www.ngdc.noaa.gov/thredds/fileServer/global/ETOPO2022/30s
P=https://www.atmosp.physics.utoronto.ca/~peltier
get() {  # url, file, expected bytes
  [ "$(stat -f%z "$2" 2>/dev/null || stat -c%s "$2" 2>/dev/null)" = "$3" ] && { echo "have $2"; return 0; }
  curl -fsSL --retry 5 --retry-delay 3 -C - -o "$2" "$1"
  s=$(stat -f%z "$2" 2>/dev/null || stat -c%s "$2"); [ "$s" = "$3" ] && echo "ok $2 $s" || { echo "BAD $2 $s, expected $3"; return 1; }
}
python3 ../pipeline/ranges.py $N/30s_bed_elev_netcdf/ETOPO_2022_v1_30s_N90W180_bed.nc etopo/bed.nc 1687950822 & a=$!
python3 ../pipeline/ranges.py $N/30s_surface_elev_netcdf/ETOPO_2022_v1_30s_N90W180_surface.nc etopo/surface.nc 1642335281 & b=$!
get https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-base/july/world.200407.3x21600x10800.jpg bluemarble/july.jpg 21125326 & c=$!
( bad=0; while read -r f; do o=ice7g/$(basename "$f"); gzip -t "$o" 2>/dev/null || { curl -fsSL --retry 5 -o "$o" "$P/$f" && gzip -t "$o" || { echo "BAD $o"; bad=1; }; }; done < ../pipeline/ice7g_files.txt; echo "ice7g: $(ls ice7g | wc -l) files"; exit $bad ) & d=$!
get $Z/7802275/files/alpcyc.1km.epic.pp.ex.1ka.nc/content alps/alpcyc.1km.epic.pp.ex.1ka.nc 433451764 & e=$!
( get $Z/15600659/files/GLACIMONTIS_SHP.zip/content glacimontis/GLACIMONTIS_SHP.zip 130153904 && unzip -qo glacimontis/GLACIMONTIS_SHP.zip -d glacimontis/shp ) & g=$!
( get "$Z/8161764/files/NADI-1%20shapefiles%20Dalton%20et%20al.%20QSR.zip/content" nadi/NADI-1.zip 54725237 && unzip -qjo nadi/NADI-1.zip -d nadi/shp ) & h=$!
( get https://store.pangaea.de/Publications/HughesA-etal_2015/DATED-1_TimeSlices_shp.zip dated/slices.zip 11545303 && unzip -qo dated/slices.zip -d dated/shp ) & i=$!
get $Z/24204118/files/ICE-NADI-1.nc/content icenadi/ICE-NADI-1.nc 12082056 & j=$!
get $Z/24204118/files/ICE-NADI-1_paleotopography.nc/content icenadi/ICE-NADI-1_paleotopography.nc 66573425 & k=$!
r=0; for p in $a $b $c $d $e $g $h $i $j $k; do wait $p || r=1; done; exit $r
