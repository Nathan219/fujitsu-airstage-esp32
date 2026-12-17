"""Place footprints + draw the board outline on the atopile-generated PCB.

Run with KiCad's bundled Python:
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/layout_place.py

Coordinates are mm from the board's top-left corner (board origin = ORIGIN).
Footprints are found by their atopile instance (the KiCad "atopile_address" field
or reference), so this survives re-numbering of designators.
"""
import sys, pathlib
import pcbnew

PCB = pathlib.Path(__file__).resolve().parent.parent / "hardware/layouts/default/default.kicad_pcb"
ORIGIN = (100.0, 100.0)
W, H = 62.0, 30.0

# atopile instance name -> (x, y, rotation_deg, side)  side: "F" or "B"
PLACEMENT = {
    "j_port":     (12.69, 6.0, -90, "F"),   # USB-A receptacle, mouth out of the left edge
    "f_in":       (17.8, 2.6, 0, "F"),
    "d_rev":      (23.7, 2.6, 180, "F"),     # anode (V12_F) left, cathode (V12) right
    "tvs_in":     (19.4, 6.4, 0, "F"),
    "c_12v_bulk": (24.8, 6.2, 0, "F"),
    "c_12v_hf":   (24.8, 8.4, 0, "F"),
    "psu":        (31.0, 9.8, 0, "F"),       # pins along y=9.8, body toward the top edge
    "q_rx":       (22.0, 12.0, 0, "F"),
    "r_rx_hv":    (18.4, 10.6, 0, "F"),
    "r_rx_lv":    (25.6, 10.6, 0, "F"),
    "q_tx":       (22.0, 17.4, 0, "F"),
    "r_tx_hv":    (18.4, 16.0, 0, "F"),
    "r_tx_lv":    (25.6, 16.0, 0, "F"),
    "mcu":        (51.0, 12.1, 0, "F"),      # XIAO, USB-C at the top edge
    # under the socketed XIAO (≈8 mm clearance): 5 V output cap + OR-ing diode
    "c_5v":       (46.6, 8.6, 90, "F"),
    "d_5v":       (51.4, 6.0, 180, "F"),     # anode (V5) left, cathode (V5_XIAO) right
    "r_led":      (53.2, 26.0, 0, "F"),
    "led":        (57.0, 26.0, 0, "F"),
    "j_i2c":      (34.0, 27.2, 90, "F"),     # 1x4 along the bottom edge
    "r_sda":      (38.0, 23.6, 0, "F"),
    "r_scl":      (41.8, 23.6, 0, "F"),
    "j_alt":      (9.0, 27.2, 90, "F"),      # pigtail alternative to the USB-A
}
HOLES = [(3.6, 26.4), (24.0, 26.4)]          # M3 mounting holes


def atopile_name(fp):
    for key in ("atopile_address", "atopile_name"):
        if fp.HasField(key):
            return fp.GetFieldText(key).split(".")[-1]
    return None


def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def main():
    b = pcbnew.LoadBoard(str(PCB))
    found = set()
    for fp in b.GetFootprints():
        name = atopile_name(fp)
        if name not in PLACEMENT:
            if not fp.GetReference().startswith("H"):
                print("unplaced:", fp.GetReference(), name)
            continue
        x, y, rot, side = PLACEMENT[name]
        if side == "B" and not fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetPosition(mm(x, y))
        fp.SetOrientationDegrees(rot)
        found.add(name)
    missing = set(PLACEMENT) - found
    if missing:
        sys.exit(f"placement names not on board: {missing}")

    # board outline (replace any existing Edge.Cuts), 1 mm corner radius
    for d in list(b.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts:
            b.Remove(d)
    rect = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECTANGLE)
    rect.SetStart(mm(0, 0))
    rect.SetEnd(mm(W, H))
    rect.SetCornerRadius(pcbnew.FromMM(1.0))
    rect.SetLayer(pcbnew.Edge_Cuts)
    rect.SetWidth(pcbnew.FromMM(0.1))
    b.Add(rect)

    # mounting holes (NPTH)
    lib = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/MountingHole.pretty"
    existing = {fp.GetReference(): fp for fp in b.GetFootprints() if fp.GetReference().startswith("H")}
    for i, (x, y) in enumerate(HOLES, 1):
        h = existing.get(f"H{i}")
        if h is None:
            h = pcbnew.FootprintLoad(lib, "MountingHole_3.2mm_M3")
            h.SetReference(f"H{i}")
            b.Add(h)
        h.SetPosition(mm(x, y))

    b.Save(str(PCB))
    print("placed", len(found), "footprints;", len(HOLES), "holes")


if __name__ == "__main__":
    main()
