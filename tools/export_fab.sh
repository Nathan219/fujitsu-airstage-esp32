#!/bin/sh
# Export JLCPCB-style fabrication files + renders into hardware/fab/
set -e
cd "$(dirname "$0")/.."
K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
B=hardware/layouts/default/default.kicad_pcb
F=hardware/fab
rm -rf "$F"; mkdir -p "$F/gerbers"
$K pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
   --subtract-soldermask --no-x2 -o "$F/gerbers/" "$B" >/dev/null
$K pcb export drill --format excellon --excellon-separate-th --generate-map --map-format pdf \
   -o "$F/gerbers/" "$B" >/dev/null
(cd "$F/gerbers" && zip -q ../fujitsu-airstage-esp32-gerbers.zip *)
$K pcb export pos --format csv --units mm --side both --exclude-dnp -o "$F/positions.csv" "$B" >/dev/null
cp hardware/build/builds/default/default.bom.csv "$F/bom.csv" 2>/dev/null || true
$K pcb render --side top --width 1400 --height 1100 --quality high -o "$F/render-top.png" "$B" >/dev/null
$K pcb render --side bottom --width 1400 --height 1100 --quality high -o "$F/render-bottom.png" "$B" >/dev/null
$K pcb export pdf --layers F.Cu,F.SilkS,Edge.Cuts,F.Fab --mode-single -o "$F/assembly-top.pdf" "$B" >/dev/null
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
$KPY tools/export_pcbway.py 2>&1 | grep -v wxApp || true
for f in "$F"/pcbway/*.csv; do python3 tools/csv_to_xlsx.py "$f"; done
ls -1 "$F" "$F/gerbers"
