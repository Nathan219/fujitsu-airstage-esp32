"""Write PCBWay assembly files (BOM + centroid) into hardware/fab/pcbway/.

PCBWay places the SMD parts and the Wurth USB-A socket (through-hole). The
XIAO is left off for hand soldering; pass --no-socket to leave the socket off too. Run with KiCad's Python.
"""
import csv, os, sys
from collections import OrderedDict
import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = os.path.join(ROOT, "hardware/layouts/default/default.kicad_pcb")
OUT = os.path.join(ROOT, "hardware/fab/pcbway")
HAND = {"mcu"}                          # atopile names, hand-soldered (designators can renumber)
if "--no-socket" in sys.argv:
    HAND.add("j_port")

DESC = {
    "C_10u_25V_0805": "Capacitor 10uF 25V X5R 0805",
    "C_100n_50V_0603": "Capacitor 100nF 50V X7R 0603",
    "C_22u_25V_0805": "Capacitor 22uF 25V X5R 0805",
    "D_SS14_SMA": "Schottky diode 40V 1A SMA",
    "D_TVS_SMAJ18A": "TVS diode 18V unidirectional SMA",
    "F_PTC_500mA_1206": "PTC resettable fuse 0.5A hold 24V 1206",
    "L_6u8_4018": "Inductor 6.8uH 4x4x1.8mm",
    "LED_Green_0603": "LED green 0603",
    "BSS138_SOT23": "N-MOSFET 50V 0.2A SOT-23",
    "R_1k_0603": "Resistor 1k 1% 0603",
    "R_10k_0603": "Resistor 10k 1% 0603",
    "R_4k7_0603": "Resistor 4.7k 1% 0603",
    "AP63205WU": "Buck regulator 5V 2A TSOT-23-6",
    "USB_A_Receptacle": "USB-A receptacle, horizontal, through-hole",
}

b = pcbnew.LoadBoard(BOARD)
pts = [pt for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts
       for pt in (d.GetStart(), d.GetEnd())]
x0 = pcbnew.ToMM(min(p.x for p in pts))   # board origin = lower-left corner of the outline
y1 = pcbnew.ToMM(max(p.y for p in pts))

groups, cpl = OrderedDict(), []
for f in sorted(b.GetFootprints(), key=lambda f: (f.GetReference()[0], int(''.join(c for c in f.GetReference() if c.isdigit()) or 0))):
    ref = f.GetReference()
    mpn = f.GetFieldText("Partnumber") if f.HasField("Partnumber") else ""
    addr = f.GetFieldText("atopile_address") if f.HasField("atopile_address") else ""
    if not mpn or f.IsDNP() or addr in HAND:
        continue
    lib = f.GetFPID().GetLibNickname().wx_str() if hasattr(f.GetFPID().GetLibNickname(), "wx_str") else str(f.GetFPID().GetLibNickname())
    tht = bool(f.GetAttributes() & pcbnew.FP_THROUGH_HOLE)
    key = (f.GetFieldText("Manufacturer"), mpn)
    g = groups.setdefault(key, {"refs": [], "desc": DESC.get(lib, lib),
                                "pkg": str(f.GetFPID().GetLibItemName()), "type": "THT" if tht else "SMD"})
    g["refs"].append(ref)
    p = f.GetPosition()
    cpl.append([ref, f"{pcbnew.ToMM(p.x) - x0:.3f}", f"{y1 - pcbnew.ToMM(p.y):.3f}",
                "Top" if f.GetLayer() == pcbnew.F_Cu else "Bottom", f"{f.GetOrientationDegrees() % 360:.1f}"])

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "pcbway-bom.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Item #", "Designator", "Qty", "Manufacturer", "Mfg Part #", "Description / Value", "Package/Footprint", "Type"])
    for i, ((mfr, mpn), g) in enumerate(groups.items(), 1):
        w.writerow([i, ", ".join(g["refs"]), len(g["refs"]), mfr, mpn, g["desc"], g["pkg"], g["type"]])
with open(os.path.join(OUT, "pcbway-centroid.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Designator", "Mid X (mm)", "Mid Y (mm)", "Layer", "Rotation"])
    w.writerows(cpl)
print(f"{sum(len(g['refs']) for g in groups.values())} parts in {len(groups)} BOM lines; hand-solder: {sorted(HAND)}")
