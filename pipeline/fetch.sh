#!/bin/bash
# Download the raw inputs (~5.8 GB) into earthlab/raw. Resumes partial files; safe to run again.
cd "$(dirname "$0")/../raw" || exit 1
mkdir -p ice7g etopo bluemarble alps glacimontis nadi dated icenadi beyer lgmr pollen sahara pism lima sleip magicc ais2300 gris hadcrut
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
get $Z/7388091/files/Beyer2020_annual_vars_v1.2.2.nc/content beyer/annual.nc 323470733 & l=$!
L=https://www.ncei.noaa.gov/pub/data/paleo/reconstructions/osman2021
get $L/LGMR_SAT_climo.nc lgmr/sat.nc 13300222 & m=$!; get $L/LGMR_GMST_climo.nc lgmr/gmst.nc 16027 & n=$!
( get $Z/24688429/files/Biomization.zip/content pollen/biomization.zip 18401100 && unzip -qo pollen/biomization.zip -d pollen/x ) & o=$!
( get "$Z/24688429/files/Supplementary%20data.zip/content" pollen/supp.zip 59105307 && unzip -qo pollen/supp.zip -d pollen/x ) & q=$!
get $Z/25425537/files/xokm.fracPFTs_mm_srf.monthly.nc/content sahara/pft.nc 816972894 & s=$!
( get https://lima.usgs.gov/jp2_100pct.zip lima/jp2_100pct.zip 201616091 && unzip -qo lima/jp2_100pct.zip -d lima/jp2_100pct ) & t=$!
( [ "$(stat -f%z pism/best6165.nc 2>/dev/null || stat -c%s pism/best6165.nc 2>/dev/null)" = 235934220 ] || python3 -I ../pipeline/zipget.py https://hs.pangaea.de/model/PISM/Albrecht-etal_2019/parameter-ensemble/Part2_pism_paleo_ensemble_v2.zip datapub/model_data/pism1.0_paleo06_6165/extra_paleo_more.nc pism/best6165.nc ) & u=$!
get $Z/25379256/files/SLEIP_GMSLR_CMIP7_ScenarioMIP.csv/content sleip/cmip7.csv 13175746 & v=$!
get $Z/23875147/files/magicc-v7-6-0a3_cmip7-scenariomip_assessed-gsat_1750-2500.csv.gz/content magicc/gsat.csv.gz 11793907 & w=$!
get $Z/24238754/files/ice_thickness_stats_multi_scenarios.nc/content ais2300/thick.nc 25143533 & x=$!
curl -fsS -o hadcrut/annual.csv https://www.metoffice.gov.uk/hadobs/hadcrut5/data/HadCRUT.5.1.0.0/analysis/diagnostics/HadCRUT.5.1.0.0.analysis.summary_series.global.annual.csv & y=$!      # grows every year: no fixed size
# Greenland: single years out of large files, read in parts (needs numpy and h5py)
PY=${PY:-../../chicxulub/.venv/bin/python}; pism() { u=urn:uuid:$2; $PY -I ../pipeline/grisget.py gris pism $1 $u $(curl -s "https://cn.dataone.org/cn/v2/query/solr/?q=id:%22$u%22&fl=size&wt=json" | grep -o '"size":[0-9]*' | cut -d: -f2); }
( [ -s gris/gl.npz ] || $PY -I ../pipeline/grisget.py gris gl detrun_ctrltransgrisv2_pc1_id1.nc 2018 2060 2100 2150 2204; [ -s gris/pism26.npz ] || pism 26 fb7434d1-dd6f-4c4e-8164-b7a4831d95f2; [ -s gris/pism45.npz ] || pism 45 d66123da-871f-4072-b859-8d8796b30a3f ) & z=$!
r=0; for p in $v $w $x $y $z $a $b $c $d $e $g $h $i $j $k $l $m $n $o $q $s $t $u; do wait $p || r=1; done; exit $r
