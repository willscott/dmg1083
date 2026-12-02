"""Power-path copper audit: copper width across cut lines (from the filled zones + tracks), vias, IPC temperature rise.
usage: power_audit.py <board.kicad_pcb> <BOARD_H>   (KiCad python)"""
import sys
import pcbnew

PCB, H = sys.argv[1], float(sys.argv[2])
b = pcbnew.LoadBoard(PCB)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
NM = 1e6
ox = b.GetDesignSettings().GetAuxOrigin()
OX, OY = ox.x / NM, ox.y / NM - H


def copper(net, layer):
    ps = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetNetname() == net and z.IsOnLayer(layer):
            ps.BooleanAdd(z.GetFilledPolysList(layer))
    for t in b.GetTracks():
        if t.GetNetname() == net and t.IsOnLayer(layer):
            t.TransformShapeToPolygon(ps, layer, 0, 5000, pcbnew.ERROR_INSIDE)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == net and p.IsOnLayer(layer):
                p.TransformShapeToPolygon(ps, layer, 0, 5000, pcbnew.ERROR_INSIDE)
    ps.Simplify()
    return ps


def width(ps, x0, x1, y0, y1, horiz=True, d=0.02):
    """copper width crossing a thin cut (horizontal cut at y0 over x0..x1, or vertical at x0 over y0..y1)"""
    r = pcbnew.SHAPE_POLY_SET()
    r.NewOutline()
    if horiz:
        pts = [(x0, y0), (x1, y0), (x1, y0 + d), (x0, y0 + d)]
    else:
        pts = [(x0, y0), (x0 + d, y0), (x0 + d, y1), (x0, y1)]
    for x, y in pts:
        r.Append(int((x + OX) * NM), int((y + OY) * NM))
    r.BooleanIntersection(ps)
    return r.Area() / (d * NM) / NM


def scan(ps, x0, x1, ya, yb, step=0.25):
    best = (1e9, None)
    y = ya
    while y <= yb:
        w = width(ps, x0, x1, y, y)
        best = min(best, (w, round(y, 2)))
        y += step
    return best


def dT(I, w_mm, oz):     # IPC-2221 external-layer curve (close to the IPC-2152 base chart), no plane credit
    A = w_mm / 0.0254 * 1.378 * oz
    return (I / (0.048 * A ** 0.725)) ** (1 / 0.44)


def report(label, w):
    if w <= 0:
        print("  %-46s  0 mm (no copper on this cut)" % label)
        return
    if "VBUS" in label:      # 65 W PD contract: 3.25 A max at 20 V
        print("  %-46s %5.2f mm | 3.25 A: %5.1f C (1oz) %5.1f C (2oz)" % (label, w, dT(3.25, w, 1), dT(3.25, w, 2)))
        return
    print("  %-46s %5.2f mm | 8 A: %5.1f C (1oz) %5.1f C (2oz) | 10 A: %5.1f C (1oz) %5.1f C (2oz)" %
          (label, w, dT(8, w, 1), dT(8, w, 2), dT(10, w, 1), dT(10, w, 2)))


if __name__ == "__main__":
    spec = eval(sys.argv[3])   # list of (label, net, layer, x0, x1, ya, yb)
    for item in spec:
        label, net, layer, x0, x1, ya, yb = item[:7]
        if len(item) > 7:      # vertical cuts: scan x from x0 to x1, each cut spans ya..yb
            ps = copper(net, pcbnew.F_Cu if layer == "F" else pcbnew.B_Cu)
            best, x = (1e9, None), x0
            while x <= x1:
                best = min(best, (width(ps, x, x, ya, yb, horiz=False), round(x, 2)))
                x += 0.25
            report("%s (narrowest at x=%s)" % (label, best[1]), best[0])
            continue
        lay = pcbnew.F_Cu if layer == "F" else pcbnew.B_Cu
        if isinstance(layer, tuple) or layer == "FB":
            pf, pb = copper(net, pcbnew.F_Cu), copper(net, pcbnew.B_Cu)
            best = (1e9, None)
            y = ya
            while y <= yb:
                w = width(pf, x0, x1, y, y) + width(pb, x0, x1, y, y)
                best = min(best, (w, round(y, 2)))
                y += 0.25
        else:
            best = scan(copper(net, lay), x0, x1, ya, yb)
        report("%s (narrowest at y=%s)" % (label, best[1]), best[0])
    # pour clearance: grow each power pour's fill by (0.3 mm - 1 um) and look for other-net copper inside it
    allnets = {t.GetNetname() for t in b.GetTracks()} | {p.GetNetname() for p in b.GetPads()} | {z.GetNetname() for z in b.Zones()}
    for pn in ("/VBUS", "/+5V_TILE", "/SW"):
        for L, ln in ((pcbnew.F_Cu, "F"), (pcbnew.B_Cu, "B")):
            fill = pcbnew.SHAPE_POLY_SET()
            for z in b.Zones():
                if z.GetNetname() == pn and z.IsOnLayer(L) and z.GetZoneName().startswith("power"):
                    fill.BooleanAdd(z.GetFilledPolysList(L))
            if fill.OutlineCount() == 0:
                continue
            worst = None
            for d in (0.30, 0.25, 0.20, 0.15, 0.10):
                g = pcbnew.SHAPE_POLY_SET(fill)
                g.Inflate(int((d - 0.001) * NM), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 5000)
                hit = False
                for other in allnets:
                    if other in (pn, ""):
                        continue
                    o = copper(other, L)
                    o.BooleanIntersection(g)
                    if o.Area() > 0:
                        hit = True
                        break
                if hit:
                    worst = d
                else:
                    break
            print("  pour %-10s %s.Cu: other-net copper %s" % (pn, ln, "kept >= 0.30 mm away" if worst is None
                                                              else "found within %.2f mm" % worst))
    vias = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.setdefault(t.GetNetname(), []).append((round(t.GetPosition().x / NM - OX, 2), round(t.GetPosition().y / NM - OY, 2),
                                                        t.GetWidth(pcbnew.F_Cu) / NM, t.GetDrillValue() / NM))
    for n in ("/VBUS", "/+5V_TILE", "GND"):
        v = vias.get(n, [])
        print("  vias %-10s %d  (sizes %s)" % (n, len(v), sorted({(a[2], a[3]) for a in v})))
    print("VIAS_JSON", repr({n: vias.get(n, []) for n in ("/VBUS", "/+5V_TILE", "GND")}))
