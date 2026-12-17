"""Tidy silkscreen: move reference designators to a free spot next to each part,
shrink them, hide values, and add connector / board labels. Run after layout_route.py
with KiCad's bundled Python."""
import pathlib
import pcbnew

PCB = pathlib.Path(__file__).resolve().parent.parent / "hardware/layouts/default/default.kicad_pcb"
ORIGIN = (100.0, 100.0)
W, H = 54.4, 30.0
TXT = 0.8          # mm text height
ON_BODY = {"d_rev"}
LABELS = [         # (text, x, y, layer, rotation, size)
    ("3V3 GND SDA SCL", 10.4, 25.3, pcbnew.F_SilkS, 0, 0.8),
    ("12V GND", 7.8, 2.4, pcbnew.F_SilkS, 0, 0.8),
    ("Wi-Fi port - NOT USB", 25.0, 28.9, pcbnew.B_SilkS, 0, 1.0),
    ("AIRSTAGE-ESP32 dongle v0.4", 27.4, 15.0, pcbnew.B_SilkS, 0, 1.2),
    ("Designed by Claude", 27.4, 17.4, pcbnew.B_SilkS, 0, 1.0),
    ("unplug before USB-C", 43.0, 28.9, pcbnew.B_SilkS, 0, 0.8),   # under the XIAO USB-C edge
    ("Be kind to all kinds", 25.8, 21.0, pcbnew.B_SilkS, 0, 1.0),
    ("GO VEGAN", 51.9, 15.0, pcbnew.F_SilkS, 90, 1.5),   # pull end: sticks out of the slot
]


def iu(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(x + ORIGIN[0]), pcbnew.FromMM(y + ORIGIN[1]))


def mmbox(bb):
    return (pcbnew.ToMM(bb.GetLeft()) - ORIGIN[0], pcbnew.ToMM(bb.GetTop()) - ORIGIN[1],
            pcbnew.ToMM(bb.GetRight()) - ORIGIN[0], pcbnew.ToMM(bb.GetBottom()) - ORIGIN[1])


def overlap(a, b, m=0.15):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


def main():
    b = pcbnew.LoadBoard(str(PCB))
    for d in list(b.GetDrawings()):          # remove labels from a previous run
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            b.Remove(d)
    blocked = []                             # pads (+mask margin) and holes
    for fp in b.GetFootprints():
        fp.Value().SetVisible(False)
        for g in fp.GraphicalItems():
            if g.GetLayer() == pcbnew.F_SilkS and not isinstance(g, pcbnew.PCB_TEXT):
                x0, y0, x1, y1 = mmbox(g.GetBoundingBox())
                blocked.append((x0 - 0.1, y0 - 0.1, x1 + 0.1, y1 + 0.1))
        for p in fp.Pads():
            x0, y0, x1, y1 = mmbox(p.GetBoundingBox())
            blocked.append((x0 - 0.15, y0 - 0.15, x1 + 0.15, y1 + 0.15))
    placed = []
    for text, x, y, layer, rot, size in LABELS:
        t = pcbnew.PCB_TEXT(b)
        t.SetText(text); t.SetLayer(layer); t.SetPosition(iu(x, y))
        t.SetTextAngleDegrees(rot)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        t.SetTextThickness(pcbnew.FromMM(size * 0.15))
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        b.Add(t)
        if layer == pcbnew.F_SilkS:
            placed.append(mmbox(t.GetBoundingBox()))
    fps = sorted(b.GetFootprints(), key=lambda f: f.GetReference())
    for fp in fps:
        ref = fp.Reference()
        if fp.GetReference().startswith("H"):
            ref.SetVisible(False)
            continue
        ref.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(TXT), pcbnew.FromMM(TXT)))
        ref.SetTextThickness(pcbnew.FromMM(0.12))
        ref.SetTextAngleDegrees(0)
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        x0, y0, x1, y1 = mmbox(cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False))
        cx, cyy = (x0 + x1) / 2, (y0 + y1) / 2
        own = [(px0, py0, px1, py1) for (px0, py0, px1, py1) in blocked]
        cands = [(cx, y0 - 0.6, 0), (cx, y1 + 0.6, 0), (x0 - 0.7, cyy, 90), (x1 + 0.7, cyy, 90),
                 (x0 - 1.4, cyy, 0), (x1 + 1.4, cyy, 0)]
        for r in (0.4, 0.8, 1.2, 1.8, 2.5):          # widening ring search
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
                for rot in (0, 90):
                    cands.append((cx + dx * ((x1 - x0) / 2 + r + 0.8), cyy + dy * ((y1 - y0) / 2 + r + 0.4), rot))
        cands.append((cx, cyy, 0))                     # last resort: on the body, between pads
        addr = fp.GetFieldText("atopile_address") if fp.HasField("atopile_address") else ""
        if addr in ON_BODY:                            # manual: label sits on the part body
            cands = [(cx, cyy, 0)]
        if fp.HasField("atopile_address") and fp.GetFieldText("atopile_address") == "mcu":
            cands = [(40.0, 8.0, 0)] + cands
        best = None
        for (tx, ty, rot) in cands:
            ref.SetTextAngleDegrees(rot)
            ref.SetPosition(iu(tx, ty))
            bb = mmbox(ref.GetBoundingBox())
            inside = bb[0] > 0.3 and bb[1] > 0.3 and bb[2] < W - 0.3 and bb[3] < H - 0.3
            if inside and not any(overlap(bb, o) for o in own) and not any(overlap(bb, o) for o in placed):
                best = (tx, ty, bb, rot)
                break
        if best is None:
            ref.SetVisible(False)                       # nothing free: hide it (assembly PDF still shows it)
            print("  no free spot for", fp.GetReference(), "- reference hidden")
        else:
            ref.SetTextAngleDegrees(best[3])
            ref.SetPosition(iu(best[0], best[1]))
            placed.append(best[2])
    b.Save(str(PCB))
    print("silkscreen tidied")


if __name__ == "__main__":
    main()
