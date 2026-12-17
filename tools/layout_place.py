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
W, H = 54.4, 30.0       # slot is 46 x 34 x 8.7 mm; the outer ~6 mm sticks out as a grip
THICKNESS = 0.8         # mm: thin board keeps the top-mount socket's opening near the slot centre
NOTCH = None            # (depth, width) for a mid-mount socket; None for the top-mount Wurth part

# atopile instance name -> (x, y, rotation_deg, side)  side: "F" or "B"
# Everything on top; the receptacle shell straddles the board in its notch.
PLACEMENT = {
    # USB-A receptacle (Wurth 61400416021, THT): footprint origin = board edge, mouth out of the left
    "j_port":     (0.0, 15.0, -90, "F"),
    # XIAO soldered flat, USB-C out of the right edge, antenna end toward the middle
    "mcu":        (40.0, 18.3, 180, "F"),    # USB-C faces the long bottom edge (slot wall when installed); antenna up
    # protection along the top-left
    "f_in":       (13.4, 2.2, 0, "F"),
    "d_rev":      (19.5, 2.4, 180, "F"),     # anode (V12_F) left, cathode (V12) right
    "tvs_in":     (18.2, 6.1, 0, "F"),
    # 12 V -> 5 V buck along the top
    "c_12v_bulk": (24.2, 2.4, 90, "F"),
    "c_12v_hf":   (28.0, 6.5, 0, "F"),      # straight across u_buck pin 3 (VIN, left) and pin 4 (GND, right)
    "u_buck":     (28.0, 4.0, 0, "F"),
    "c_bst":      (28.0, 0.9 + 0.4, 0, "F"),
    "l_buck":     (33.6, 3.4, 0, "F"),
    "c_out1":     (37.8, 2.6, 90, "F"),
    "c_out2":     (40.2, 2.6, 90, "F"),
    # level shifters between the receptacle and the XIAO
    "q_tx":       (25.4, 9.7, 0, "F"),      # ESP -> unit
    "r_tx_hv":    (18.8, 11.8, 90, "F"),
    "r_tx_lv":    (21.8, 11.8, 90, "F"),
    "q_rx":       (20.4, 19.4, 0, "F"),      # unit -> ESP
    "r_rx_hv":    (18.8, 15.8, 90, "F"),
    "r_rx_lv":    (21.8, 15.8, 90, "F"),
    # below the XIAO: status LED, 5 V OR-ing diode
    "r_led":      (22.9, 23.4, 0, "F"),
    "led":        (26.2, 23.4, 180, "F"),    # cathode (GND) right, into the pour
    "c_5v_xiao":  (29.0, 24.3, 90, "F"),    # 22 uF right at the XIAO 5V pad: pad 1 (V5_XIAO) low, pad 2 (GND) high
    "d_5v":       (26.5, 28.0, 180, "F"),    # anode (V5) left, cathode (V5_XIAO) right
    # I2C wire pads (no header fitted) + pull-ups, bottom-left
    "j_i2c":      (6.6, 27.6, 90, "F"),
    "j_12v":      (6.5, 4.7, 90, "F"),       # bench 12 V in: pin 1 = 12 V, pin 2 = GND (bare pads)
    "r_sda":      (18.0, 27.6, 0, "F"),
    "r_scl":      (21.4, 27.6, 0, "F"),
}
# four M2 holes, 50.1 x 25.8 mm apart, for a two-part case. The two at the outer end
# also take a strap/tab across them to pull the dongle straight out.
HOLES = [(52.2, 2.1), (52.2, 27.9), (2.1, 2.1), (2.1, 27.9)]
HOLE_FP = "MountingHole_2.2mm_M2"
DNP = {"j_i2c", "j_12v"}                              # I2C: bare pads, solder the sensor's wires


def outline():
    """board outline: 0.8 mm chamfered corners, notch for the mid-mount receptacle."""
    c = 0.8
    pts = [(c, 0), (W - c, 0), (W, c), (W, H - c), (W - c, H), (c, H), (0, H - c)]
    if NOTCH:
        nd, nw = NOTCH
        ny0, ny1 = H / 2 - nw / 2, H / 2 + nw / 2
        pts += [(0, ny1), (nd, ny1), (nd, ny0), (0, ny0)]
    return pts + [(0, c)]


def atopile_name(fp):
    for key in ("atopile_address", "atopile_name"):
        if fp.HasField(key):
            return fp.GetFieldText(key).split(".")[-1]
    return None


def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def main():
    b = pcbnew.LoadBoard(str(PCB))
    try:
        b.GetDesignSettings().SetBoardThickness(pcbnew.FromMM(THICKNESS))
    except AttributeError:
        pass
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
        if name in DNP:
            fp.SetDNP(True); fp.SetExcludedFromBOM(True); fp.SetExcludedFromPosFiles(True)
        found.add(name)
    missing = set(PLACEMENT) - found
    if missing:
        sys.exit(f"placement names not on board: {missing}")

    # board outline (replace any existing Edge.Cuts), 1 mm corner radius
    for d in list(b.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts:
            b.Remove(d)
    pts = outline()
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        seg = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(mm(x0, y0)); seg.SetEnd(mm(x1, y1))
        seg.SetLayer(pcbnew.Edge_Cuts); seg.SetWidth(pcbnew.FromMM(0.1))
        b.Add(seg)

    # mounting holes (NPTH)
    lib = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/MountingHole.pretty"
    existing = {fp.GetReference(): fp for fp in b.GetFootprints() if fp.GetReference().startswith("H")}
    for i, (x, y) in enumerate(HOLES, 1):
        h = existing.get(f"H{i}")
        if h is None:
            h = pcbnew.FootprintLoad(lib, HOLE_FP)
            h.SetReference(f"H{i}")
            b.Add(h)
        h.SetPosition(mm(x, y))

    b.Save(str(PCB))
    print("placed", len(found), "footprints;", len(HOLES), "holes")


if __name__ == "__main__":
    main()
