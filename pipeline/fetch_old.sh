#!/bin/bash
# Inputs for 191 to 21 thousand years ago (~1.2 GB) into earthlab/raw/old. Safe to run again.
cd "$(dirname "$0")/../raw" || exit 1; mkdir -p old/{nh,krapp,pism,gsm,outlines,gris,sea}; cd old || exit 1
Z=https://zenodo.org/api/records; G="python3 -I ../../pipeline/zipget.py"
get() { [ -s "$2" ] || { curl -fsSL --retry 5 --retry-delay 3 -o "$2.part" "$1" && mv "$2.part" "$2"; } && echo "have $2 $(wc -c < "$2")" || { echo "BAD $2"; return 1; }; }
zip() { [ -s "$3" ] || { $G "$1" "$2" "$3.part" && mv "$3.part" "$3"; } && echo "have $3 $(wc -c < "$3")" || { echo "BAD $3"; return 1; }; }
P=()
# Scherrenberg et al. 2024: northern ice sheets of the last 782,000 years, baseline run
for k in fields_NAM fields_EAS fields_GRL scalar_output_global scalar_output_NAM scalar_output_EAS scalar_output_GRL; do zip $Z/11634769/files/Model_Output.zip/content results_Baseline/$k.nc nh/$k.nc & P+=($!); done
# Krapp et al. 2021: vegetation and climate, every 1000 years
for k in biome_v2.3.0 bio01_v1.4.0 bio12_v1.4.0; do get $Z/24906555/files/Krapp2021_$k.nc/content krapp/$k.nc & P+=($!); done
# Albrecht et al. 2020: Antarctica over 210,000 years, reference run
A=https://hs.pangaea.de/model/PISM/Albrecht-etal_2019/model-sensitivity/Part1_pism_paleo_sensitivity_v2.zip
for k in ts; do zip $A datapub/model_data/forcing2550_TPSO/results/${k}_forcing_16km_210000yrs.nc pism/$k.nc & P+=($!); done
# Spratt & Lisiecki 2016: sea level
get https://www.ncei.noaa.gov/pub/data/paleo/contributions_by_author/spratt2016/spratt2016.txt sea/spratt2016.txt & P+=($!)
# Larson et al. 2026: Greenland at its smallest in the Eemian, the 15 accepted runs
W=(data/minimum_LIG_margins/present_day_reference.nc=today.nc README.md=README.md)
for n in 396 397 398 399 400 401 403 404 406 407 408 409 428 429 430; do W+=(data/minimum_LIG_margins/run$n.nc=min$n.nc data/ice_volume_sea_level/run$n.nc=vol$n.nc); done
python3 -I ../../pipeline/zipmany.py $Z/23483289/files/zenodo_dataset.zip/content gris "${W[@]}" & P+=($!)
# Antarctic histories since the last interglacial (GSM), and the mapped outlines of Batchelor et al. 2019
python3 -I ../../pipeline/target.py $Z/15811336/files/AN3sigHVSS.tar/content gsm idatVolAr idHF.nn60057 idHF.nn64233 idHF.nn62887 & P+=($!)
python3 -I ../../pipeline/outlines.py outlines & P+=($!)
r=0; for p in "${P[@]}"; do wait $p || r=1; done; exit $r
