"""Freerouting step 1: build the placed board (hand-laid USB fan-out, escapes, fixed vias, GND stubs,
power copper) and export it as Specctra DSN for Freerouting.  Run with KiCad's Python."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import gen_pcb as g  # noqa: E402
import pcbnew  # noqa: E402

DSN = os.path.join(g.ROOT, g.D.PROJECT + ".dsn")
HELPER_W = 0.613   # unique width marks the temporary zone-helper tracks
GROW = 0.15        # helpers overhang the pour by 0.15 mm: routed copper keeps 0.15 + 0.15 = 0.3 mm from the pours


def main():
    board, nets, fps = g.build_board()
    pre = os.environ.get("FR_PRE_SES")      # routes from a Freerouting pre-pass (FR_FIRST nets): keep + lock
    if pre and os.path.exists(pre):
        if not pcbnew.ImportSpecctraSES(board, pre):
            raise SystemExit("pre-pass SES import failed")
        for t in list(board.GetTracks()):
            if t.GetClass() == "PCB_TRACK" and abs(t.GetWidth() - int(HELPER_W * g.NM)) < 2000:
                board.Delete(t)
        print("pre-pass routes imported:", pre)
    g.outline(board)
    g.silkscreen(board)
    board.GetDesignSettings().SetAuxOrigin(g.P(0, g.D.BOARD_H))
    g.silk_line(board, 0, -5.0, 50.0, -5.0, 0.3, pcbnew.Dwgs_User)
    for xx in (0, 10, 20, 30, 40, 50):
        g.silk_line(board, xx, -6.0, xx, -4.0, 0.2, pcbnew.Dwgs_User)
    g.text(board, "Print at 100% / actual size: this bar must measure 50.0 mm", 25.0, -8.0, 1.5, layer=pcbnew.Dwgs_User)
    for (vnet, vx, vy, vd, vdr) in [("GND", x, y, 0.6, 0.3) for (x, y) in g.D.GND_VIAS] + list(getattr(g.D, "USB_VIAS", [])):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(g.P(vx, vy))
        v.SetWidth(int(vd * g.NM))
        v.SetDrill(int(vdr * g.NM))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNetCode(nets[vnet].GetNetCode())
        board.Add(v)
    for pad in fps["J2"].Pads():
        pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    # fixed geometry + GND stub vias from our own router (no signal routing)
    r = g.Router(board, nets)
    gnd = nets["GND"].GetNetCode()
    done = getattr(g.D, "PADS_DONE", set())
    for p in board.GetPads():
        if p.GetNetCode() == gnd and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            c = p.GetPosition()
            if g.in_zone(c.x / g.NM - g.OX, c.y / g.NM - g.OY, "GND"):
                continue
            if (p.GetParentFootprint().GetReference(), p.GetNumber()) in done:
                continue
            if not r.route_gnd_stub(p):
                print("GND stub failed:", p.GetParentFootprint().GetReference(), p.GetNumber(),
                      round(c.x / g.NM - g.OX, 2), round(c.y / g.NM - g.OY, 2))
    # keep only deliberate copper: fixed traces (USB fan-out, BOOT, AGND...) and GND stub vias/escapes
    fixed = set()
    for t in list(getattr(g.D, "FIXED_TRACKS", [])) + list(getattr(g.D, "USB_TRACKS", [])):
        for (x1, y1), (x2, y2) in zip(t[1], t[1][1:]):
            fixed.add((round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3)))
    r.stubs = [st for st in r.stubs if st[0] == gnd or (round(st[1], 3), round(st[2], 3), round(st[3], 3), round(st[4], 3)) in fixed]
    r.emit()
    for t in board.GetTracks():      # pre-placed copper is protected in the DSN (Freerouting keeps it)
        t.SetLocked(True)
    # Freerouting ignores KiCad zones as obstacles: cover every power polygon with locked same-net helper
    # tracks (width HELPER_W, removed again by fr_finish.py) so other nets route around them.
    polys = [(net, poly, pcbnew.F_Cu) for net, poly in g.D.zone_rects()] + \
            [(net, poly, pcbnew.B_Cu) for net, poly in getattr(g.D, "B_ZONES", [])]
    nh = 0
    for net, poly, layer in polys:
        ys = [p[1] for p in poly]
        y = min(ys) + HELPER_W / 2 - GROW
        while y <= max(ys) - HELPER_W / 2 + GROW + 1e-6:
            xs = []
            for k in range(len(poly)):
                (x1, y1), (x2, y2) = poly[k], poly[(k + 1) % len(poly)]
                if (y1 > y) != (y2 > y):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for a, b in zip(xs[0::2], xs[1::2]):
                a, b = a + HELPER_W / 2 - GROW, b - HELPER_W / 2 + GROW
                if b > a:
                    t = pcbnew.PCB_TRACK(board)
                    t.SetStart(g.P(a, y))
                    t.SetEnd(g.P(b, y))
                    t.SetWidth(int(HELPER_W * g.NM))
                    t.SetLayer(layer)
                    t.SetNetCode(nets[net].GetNetCode())
                    t.SetLocked(True)
                    board.Add(t)
                    nh += 1
            y += HELPER_W * 0.8
    print("helper tracks:", nh)
    g.zones(board, nets)
    pcbnew.SaveBoard(g.PCB, board)
    ok = pcbnew.ExportSpecctraDSN(board, DSN)
    print("saved", g.PCB, "| DSN export:", ok, DSN)


if __name__ == "__main__":
    main()
