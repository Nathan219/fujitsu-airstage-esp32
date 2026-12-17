#!/bin/sh
# Regenerate the whole PCB layout from main.ato, reproducibly:
#   fresh atopile netlist -> place -> route -> silkscreen -> DRC + renders
# usage: tools/layout_all.sh [render-dir]
set -e
cd "$(dirname "$0")/.."
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
OUT="${1:-hardware/build/layout-check}"
rm -rf hardware/layouts hardware/build
(cd hardware && ato build 2>&1 | grep -E "Build (successful|failed)")
mkdir -p "$OUT"
for s in layout_place layout_route layout_silk; do
  $PY tools/$s.py 2>&1 | grep -vE "stdpbase|swig/python"
done
# a KiCad project file, so the board opens as a project (there is no schematic: main.ato is the source)
cat > hardware/layouts/default/default.kicad_pro <<'PRO'
{
  "board": { "design_settings": {} },
  "meta": { "filename": "default.kicad_pro", "version": 1 }
}
PRO
tools/check_layout.sh "$OUT"
