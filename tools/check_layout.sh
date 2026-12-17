#!/bin/sh
# DRC + PNG renders of the board. usage: tools/check_layout.sh <outdir>
set -e
K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
B="$(dirname "$0")/../hardware/layouts/default/default.kicad_pcb"
O="${1:-.}"
$K pcb drc --format json --severity-all --refill-zones -o "$O/drc.json" "$B" | tail -1
for L in F B; do
  $K pcb export svg --layers $L.Cu,Edge.Cuts,$L.SilkS --mode-single --fit-page-to-board --exclude-drawing-sheet -o "$O/route_$L.svg" "$B" >/dev/null
  (cd "$O" && rm -f "route_$L.svg.png" && qlmanage -t -s 2000 -o . "route_$L.svg" >/dev/null 2>&1)
done
python3 - "$O/drc.json" <<'PY'
import json,sys,collections
d=json.load(open(sys.argv[1]))
print("violations", dict(collections.Counter((x["type"],x["severity"]) for x in d["violations"])))
print("unconnected", len(d["unconnected_items"]))
for x in d["violations"]:
    if x["severity"]=="error":
        print("  ",x["type"],[(i["description"],round(i["pos"]["x"]-100,2),round(i["pos"]["y"]-100,2)) for i in x["items"]])
PY
