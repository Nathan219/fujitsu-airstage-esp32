"""Tiny 2-layer grid router + GND pours for the controller board.

Run AFTER tools/layout_place.py, with KiCad's bundled Python:
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/layout_route.py

What it does
  * removes existing tracks/vias/zones
  * routes every net except GND with A* on a 0.2 mm grid (8-direction, vias allowed)
    keeping CLEARANCE (+ a grid-safety margin) from other-net copper and the board edge
  * pours GND on both layers and drops stitching vias
  * saves the board; run `kicad-cli pcb drc` afterwards to verify
"""
import heapq, math, pathlib, sys
import pcbnew

PCB = pathlib.Path(__file__).resolve().parent.parent / "hardware/layouts/default/default.kicad_pcb"
ORIGIN = (100.0, 100.0)
W, H = 62.0, 30.0
G = 0.2                      # grid pitch, mm
CLEARANCE = 0.2              # copper-copper, mm
MARGIN = 0.16                # grid discretisation safety (> G*sqrt2/2)
EDGE = 0.5                   # copper to board edge
VIA_D, VIA_DRILL = 0.6, 0.3
VIA_COST = 12.0
WIDTH = {"V12_IN": 0.6, "V12_F": 0.6, "V12": 0.6, "V5": 0.6, "V5_XIAO": 0.6, "V3V3": 0.4}
DEFAULT_W = 0.3
ORDER = ["V12_IN", "V12_F", "V12", "V5", "V5_XIAO", "AC_TX", "AC_RX", "ESP_RX", "ESP_TX",
         "V3V3", "LED_DRV", "LED_A", "I2C_SDA", "I2C_SCL"]
# rectangles (board mm, layer list) where no other-net track may go: under the USB-A shell
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
ANTENNA = (42.2, 18.9, 59.8, 22.7)   # under the XIAO antenna end: no pour, no vias

NX, NY = int(W / G) + 1, int(H / G) + 1


def to_board(v):            # internal units -> board mm
    return pcbnew.ToMM(v.x) - ORIGIN[0], pcbnew.ToMM(v.y) - ORIGIN[1]


def to_iu(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(x + ORIGIN[0]), pcbnew.FromMM(y + ORIGIN[1]))


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class Obstacle:
    """copper item: rect (pads) or capsule (tracks/vias), on a set of layers, with a net."""
    def __init__(self, net, layers, kind, geom, hole=False):
        self.net, self.layers, self.kind, self.geom, self.hole = net, layers, kind, geom, hole

    def bbox(self):
        if self.kind == "rect":
            x0, y0, x1, y1 = self.geom
            return x0, y0, x1, y1
        ax, ay, bx, by, r = self.geom
        return min(ax, bx) - r, min(ay, by) - r, max(ax, bx) + r, max(ay, by) + r

    def dist(self, x, y):   # distance from point to the copper edge (<=0 inside)
        if self.kind == "rect":
            x0, y0, x1, y1 = self.geom
            dx = max(x0 - x, 0.0, x - x1)
            dy = max(y0 - y, 0.0, y - y1)
            return math.hypot(dx, dy)
        ax, ay, bx, by, r = self.geom
        return seg_dist(x, y, ax, ay, bx, by) - r


def collect(board):
    obs, pads_by_net = [], {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            x0, y0 = to_board(bb.GetOrigin())
            x1, y1 = to_board(bb.GetEnd())
            layers = tuple(l for l in LAYERS if p.IsOnLayer(l))
            npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
            net = p.GetNetname() if not npth else "__npth__"
            if npth:
                # keep a screw-head ring clear on both layers (M3 head ~5.5 mm)
                cx, cy = to_board(p.GetPosition())
                obs.append(Obstacle(net, LAYERS, "cap", (cx, cy, cx, cy, 2.9), hole=True))
                continue
            o = Obstacle(net, layers, "rect", (x0, y0, x1, y1))
            obs.append(o)
            cx, cy = to_board(p.GetPosition())
            tht = p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
            pads_by_net.setdefault(net, []).append(dict(o=o, cx=cx, cy=cy, tht=tht,
                                                        ref=fp.GetReference(), num=p.GetNumber()))
    return obs, pads_by_net


def keepouts(board):
    """F.Cu under the USB-A receptacle body (metal shell sits on the board)."""
    out = []
    for fp in board.GetFootprints():
        if fp.HasField("atopile_address") and fp.GetFieldText("atopile_address") == "j_port":
            cy = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
            x0, y0 = to_board(cy.GetOrigin()); x1, y1 = to_board(cy.GetEnd())
            out.append(Obstacle("__keepout__", (pcbnew.F_Cu,), "rect", (max(x0, 0), y0, x1, y1)))
    return out


def build_grid(obs, net, w, extra_r):
    """grid[layer][iy][ix]: 0 free, 1 own-net copper, 2 blocked. extra_r = half width of the thing placed."""
    grid = {l: [bytearray(NX) for _ in range(NY)] for l in LAYERS}
    infl = CLEARANCE + extra_r + MARGIN
    edge = EDGE + extra_r + MARGIN
    for l in LAYERS:
        g = grid[l]
        for iy in range(NY):
            y = iy * G
            row = g[iy]
            for ix in range(NX):
                x = ix * G
                if x < edge or y < edge or x > W - edge or y > H - edge:
                    row[ix] = 2
                else:   # rounded corners (r = 1 mm)
                    cxr = 1.0 if x < 1.0 else (W - 1.0 if x > W - 1.0 else None)
                    cyr = 1.0 if y < 1.0 else (H - 1.0 if y > H - 1.0 else None)
                    if cxr is not None and cyr is not None and \
                            math.hypot(x - cxr, y - cyr) > 1.0 - edge:
                        row[ix] = 2
    for o in obs:
        own = (o.net == net)
        x0, y0, x1, y1 = o.bbox()
        r = 0.0 if own else infl
        ix0, iy0 = max(0, int((x0 - r) / G)), max(0, int((y0 - r) / G))
        ix1, iy1 = min(NX - 1, int((x1 + r) / G) + 1), min(NY - 1, int((y1 + r) / G) + 1)
        for l in o.layers:
            g = grid[l]
            for iy in range(iy0, iy1 + 1):
                row = g[iy]
                for ix in range(ix0, ix1 + 1):
                    d = o.dist(ix * G, iy * G)
                    if own:
                        if d <= -0.05 and row[ix] != 2:
                            row[ix] = 1
                    elif d < r:
                        row[ix] = 2
    return grid


def route_net(obs, pads, net):
    w = WIDTH.get(net, DEFAULT_W)
    tg = build_grid(obs, net, w, w / 2)
    vg = build_grid(obs, net, w, VIA_D / 2)
    ax0, ay0, ax1, ay1 = ANTENNA
    for l in LAYERS:
        for iy in range(int((ay0 - VIA_D) / G), int((ay1 + VIA_D) / G) + 1):
            for ix in range(int((ax0 - VIA_D) / G), int((ax1 + VIA_D) / G) + 1):
                if 0 <= ix < NX and 0 <= iy < NY:
                    vg[l][iy][ix] = 2
    # cells belonging to each pad (own net)
    def pad_cells(pd):
        x0, y0, x1, y1 = pd["o"].geom
        cells = []
        for l in pd["o"].layers:
            for iy in range(max(0, int(y0 / G)), min(NY - 1, int(y1 / G) + 1) + 1):
                for ix in range(max(0, int(x0 / G)), min(NX - 1, int(x1 / G) + 1) + 1):
                    if pd["o"].dist(ix * G, iy * G) <= -0.05:
                        cells.append((l, ix, iy))
        if not cells:   # tiny pad: use the nearest cell to the centre
            ix, iy = round(pd["cx"] / G), round(pd["cy"] / G)
            cells = [(l, ix, iy) for l in pd["o"].layers]
        for c in cells:
            tg[c[0]][c[2]][c[1]] = 1
        return cells

    tht_cells = set()
    for pd in pads:
        pd["cells"] = pad_cells(pd)
        if pd["tht"]:
            tht_cells.update((ix, iy) for _, ix, iy in pd["cells"])

    connected = {c for c in pads[0]["cells"]}
    done = [pads[0]]
    todo = pads[1:]
    paths = []
    dirs = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    TURN = 0.8                       # cost per 45 degree change of direction
    while todo:
        targets = {}
        for i, pd in enumerate(todo):
            for c in pd["cells"]:
                targets[c] = i
        tx = [(pd["cx"] / G, pd["cy"] / G) for pd in todo]

        def h(ix, iy):
            best = 1e18
            for x, y in tx:
                dx, dy = abs(ix - x), abs(iy - y)
                best = min(best, max(dx, dy) + 0.414 * min(dx, dy))
            return best

        openq, came, cost = [], {}, {}
        for c in connected:
            s = (c[0], c[1], c[2], 8)            # 8 = no direction yet
            cost[s] = 0.0
            heapq.heappush(openq, (h(c[1], c[2]), 0.0, s))
        hit = None
        while openq:
            f, gc, s = heapq.heappop(openq)
            if gc > cost.get(s, 1e18):
                continue
            l, ix, iy, d = s
            if (l, ix, iy) in targets and (l, ix, iy) not in connected:
                hit = s
                break
            nbrs = []
            for nd, (dx, dy) in enumerate(dirs):
                nx, ny = ix + dx, iy + dy
                if not (0 <= nx < NX and 0 <= ny < NY):
                    continue
                if tg[l][ny][nx] == 2:
                    continue
                if dx and dy and (tg[l][iy][nx] == 2 or tg[l][ny][ix] == 2):
                    continue
                step = 1.414 if dx and dy else 1.0
                if d != 8:
                    k = abs(nd - d) % 8
                    k = min(k, 8 - k)
                    if k > 2:            # no sharper than 90 degrees
                        continue
                    step += TURN * k
                nbrs.append(((l, nx, ny, nd), step))
            ol = LAYERS[1] if l == LAYERS[0] else LAYERS[0]
            if (ix, iy) in tht_cells and tg[ol][iy][ix] != 2:
                nbrs.append(((ol, ix, iy, 8), 0.01))
            elif vg[LAYERS[0]][iy][ix] != 2 and vg[LAYERS[1]][iy][ix] != 2 and tg[ol][iy][ix] != 2:
                nbrs.append(((ol, ix, iy, 8), VIA_COST))
            for n, dc in nbrs:
                ng = gc + dc
                if ng < cost.get(n, 1e18):
                    cost[n] = ng
                    came[n] = s
                    heapq.heappush(openq, (ng + h(n[1], n[2]), ng, n))
        if hit is None:
            return None, w
        states = [hit]
        while states[-1] in came:
            states.append(came[states[-1]])
        states.reverse()
        path = []
        for st in states:
            c = (st[0], st[1], st[2])
            if not path or path[-1] != c:
                path.append(c)
        pd = todo.pop(targets[path[-1]])
        done.append(pd)
        paths.append((path, pd))
        connected.update(path)
        connected.update(pd["cells"])
    return paths, w


def emit(net, paths, w, pads_on_net, obs, out):
    """turn grid paths into segments/vias; record them in `out` and as obstacles."""
    tht_cells = set()
    for pd in pads_on_net:
        if pd["tht"]:
            tht_cells.update((ix, iy) for _, ix, iy in pd["cells"])

    def pad_of(c):
        for pd in pads_on_net:
            if c in pd["cells"]:
                return pd
        return None

    def add_seg(l, a, b):
        if a == b:
            return
        out.append(("seg", net, l, a, b, w))
        obs.append(Obstacle(net, (l,), "cap", (a[0], a[1], b[0], b[1], w / 2)))

    for path, _ in paths:
        # split into same-layer runs; layer changes become vias (unless inside a THT pad)
        runs, cur = [], [path[0]]
        for c in path[1:]:
            if c[0] != cur[-1][0]:
                runs.append(cur)
                if (c[1], c[2]) not in tht_cells:
                    x, y = c[1] * G, c[2] * G
                    out.append(("via", net, x, y))
                    obs.append(Obstacle(net, LAYERS, "cap", (x, y, x, y, VIA_D / 2)))
                cur = [c]
            else:
                cur.append(c)
        runs.append(cur)
        for run in runs:
            l = run[0][0]
            pts = [(c[1] * G, c[2] * G) for c in run]
            # snap the ends that sit inside a pad to that pad's centre
            for end in (0, -1):
                pd = pad_of(run[end])
                if pd is not None:
                    pts[end] = (pd["cx"], pd["cy"])
            # drop interior points that are inside the same pad as an end
            # merge collinear points
            simp = [pts[0]]
            for i in range(1, len(pts) - 1):
                ax, ay = simp[-1]; bx, by = pts[i]; cx, cy = pts[i + 1]
                if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) < 1e-6:
                    continue
                simp.append(pts[i])
            simp.append(pts[-1])
            for a, b in zip(simp, simp[1:]):
                add_seg(l, a, b)


def add_gnd(board, obs):
    gnd = board.FindNet("GND")
    for l in LAYERS:
        z = pcbnew.ZONE(board)
        z.SetLayer(l)
        z.SetNet(gnd)
        z.SetLocalClearance(pcbnew.FromMM(0.3))
        z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(pcbnew.FromMM(0.3))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline()
        o.NewOutline()
        for x, y in ((0, 0), (W, 0), (W, H), (0, H)):
            o.Append(to_iu(x, y))
        z.SetAssignedPriority(0)
        board.Add(z)
    # no pour under the XIAO's antenna end (bottom ~4 mm of the module)
    ka = pcbnew.ZONE(board)
    ka.SetIsRuleArea(True)
    ka.SetDoNotAllowZoneFills(True)
    ka.SetDoNotAllowTracks(False); ka.SetDoNotAllowVias(True)
    ka.SetDoNotAllowPads(False); ka.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu)
    ka.SetLayerSet(ls)
    ka.SetZoneName("antenna_keepout")
    o = ka.Outline(); o.NewOutline()
    for x, y in ((ANTENNA[0], ANTENNA[1]), (ANTENNA[2], ANTENNA[1]), (ANTENNA[2], ANTENNA[3]), (ANTENNA[0], ANTENNA[3])):
        o.Append(to_iu(x, y))
    board.Add(ka)
    obs.append(Obstacle("__antenna__", LAYERS, "rect", ANTENNA))   # keeps stitching vias out
    # stitching vias on a 3 mm lattice wherever a via fits (clear of every non-GND item)
    vg = build_grid(obs, "GND", 0, VIA_D / 2 + 0.15)
    n = 0
    for y in [1.5 + 3.0 * i for i in range(10)]:
        for x in [1.5 + 3.0 * i for i in range(21)]:
            ix, iy = round(x / G), round(y / G)
            near_pad = any(o.kind == "rect" and o.dist(ix * G, iy * G) < VIA_D / 2 + 0.5
                           for o in obs)
            if near_pad:
                continue
            if 0 <= ix < NX and 0 <= iy < NY and all(vg[l][iy][ix] == 0 for l in LAYERS):
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(to_iu(ix * G, iy * G)); v.SetWidth(pcbnew.FromMM(VIA_D))
                v.SetDrill(pcbnew.FromMM(VIA_DRILL)); v.SetNet(gnd)
                board.Add(v)
                n += 1
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    return n


def main():
    board = pcbnew.LoadBoard(str(PCB))
    for t in list(board.GetTracks()):
        board.Remove(t)
    for z in list(board.Zones()):
        board.Remove(z)
    try:   # design rules (stored in the board; the SWIG wrapper is flaky on re-loaded boards)
        ds = board.GetDesignSettings()
        ds.m_MinClearance = pcbnew.FromMM(CLEARANCE)
        ds.m_TrackMinWidth = pcbnew.FromMM(0.2)
        ds.m_ViasMinSize = pcbnew.FromMM(VIA_D)
        ds.m_MinThroughDrill = pcbnew.FromMM(VIA_DRILL)
        nc = ds.m_NetSettings.GetDefaultNetclass()
        nc.SetClearance(pcbnew.FromMM(CLEARANCE)); nc.SetTrackWidth(pcbnew.FromMM(DEFAULT_W))
        nc.SetViaDiameter(pcbnew.FromMM(VIA_D)); nc.SetViaDrill(pcbnew.FromMM(VIA_DRILL))
    except AttributeError:
        print("  (design rules already set; skipping)")
    base_obs, pads_by_net = collect(board)
    base_obs += keepouts(board)
    nets = ORDER + sorted(n for n in pads_by_net if n not in ORDER and n != "GND"
                          and not n.startswith("__") and len(pads_by_net[n]) > 1)
    nets = [n for n in nets if len(pads_by_net.get(n, [])) >= 2]
    for attempt in range(1, 9):
        obs, out, failed = list(base_obs), [], []
        for net in nets:
            pads = pads_by_net[net]
            paths, w = route_net(obs, pads, net)
            if paths is None:
                failed.append(net)
                continue
            emit(net, paths, w, pads, obs, out)
        if not failed:
            break
        print(f"  attempt {attempt}: failed {failed}; retrying with them first")
        nets = failed + [n for n in nets if n not in failed]
    for item in out:
        if item[0] == "seg":
            _, net, l, a, b, w = item
            tr = pcbnew.PCB_TRACK(board)
            tr.SetStart(to_iu(*a)); tr.SetEnd(to_iu(*b))
            tr.SetWidth(pcbnew.FromMM(w)); tr.SetLayer(l); tr.SetNet(board.FindNet(net))
            board.Add(tr)
        else:
            _, net, x, y = item
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(to_iu(x, y)); v.SetWidth(pcbnew.FromMM(VIA_D))
            v.SetDrill(pcbnew.FromMM(VIA_DRILL)); v.SetNet(board.FindNet(net))
            board.Add(v)
    print(f"  routed {len(nets) - len(failed)}/{len(nets)} nets, {sum(1 for i in out if i[0]=='via')} signal vias")
    n = add_gnd(board, obs)
    print(f"GND pours on F/B + {n} stitching vias")
    board.Save(str(PCB))
    if failed:
        sys.exit(f"unrouted: {failed}")


if __name__ == "__main__":
    main()
