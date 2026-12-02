"""Freerouting step 3: import the routed session (.ses) into the board, refill zones, save."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import gen_pcb as g  # noqa: E402
import pcbnew  # noqa: E402

SES = os.path.join(g.ROOT, g.D.PROJECT + ".ses")
board = pcbnew.LoadBoard(g.PCB)
if not pcbnew.ImportSpecctraSES(board, SES):
    raise SystemExit("SES import failed: " + SES)
# remove the temporary zone-helper tracks (fr_prep.py HELPER_W)
for t in list(board.GetTracks()):
    if t.GetClass() == "PCB_TRACK" and abs(t.GetWidth() - int(0.613 * g.NM)) < 2000:
        board.Delete(t)
FIXED_VIAS = {(round(x, 2), round(y, 2)) for (x, y) in g.D.GND_VIAS} | \
             {(round(v[1], 2), round(v[2], 2)) for v in getattr(g.D, "USB_VIAS", [])}
# Freerouting tidy-up: neck-downs below our 0.15 mm minimum -> 0.15 mm; drop dangling vias/stubs
for t in board.GetTracks():
    if t.GetClass() == "PCB_TRACK" and t.GetWidth() < int(0.15 * g.NM):
        t.SetWidth(int(0.15 * g.NM))


def touching(pt, layer, net, skip):
    for t in board.GetTracks():
        if t.m_Uuid.AsString() == skip.m_Uuid.AsString() or t.GetNetCode() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            if (t.GetPosition() - pt).EuclideanNorm() < t.GetWidth(pcbnew.F_Cu) / 2 + 1000:
                return True
        elif t.IsOnLayer(layer) and ((t.GetStart() - pt).EuclideanNorm() < 1000 or (t.GetEnd() - pt).EuclideanNorm() < 1000):
            return True
    for p in board.GetPads():
        if p.GetNetCode() == net and p.IsOnLayer(layer) and p.HitTest(pt, 0):
            return True
    for z in board.Zones():
        if not z.GetIsRuleArea() and z.GetNetCode() == net and z.IsOnLayer(layer) and z.HitTestFilledArea(layer, pt, 0):
            return True
    return False


for t in list(board.GetTracks()):      # zero-length leftovers from the SES import
    if t.GetClass() == "PCB_TRACK" and t.GetLength() < 1000:
        board.Delete(t)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
for _ in range(6):
    removed = 0
    for t in list(board.GetTracks()):
        n = t.GetNetCode()
        if t.GetNetname() == "GND":
            continue
        if t.GetClass() == "PCB_VIA" and (round(t.GetPosition().x / g.NM - g.OX, 2), round(t.GetPosition().y / g.NM - g.OY, 2)) in FIXED_VIAS:
            continue
        if t.GetClass() == "PCB_VIA":
            pt = t.GetPosition()
            f = touching(pt, pcbnew.F_Cu, n, t)
            b = touching(pt, pcbnew.B_Cu, n, t)
            if not (f and b):
                board.Delete(t)
                removed += 1
        else:
            if not (touching(t.GetStart(), t.GetLayer(), n, t) and touching(t.GetEnd(), t.GetLayer(), n, t)):
                board.Delete(t)
                removed += 1
    print("cleanup removed", removed)
    if not removed:
        break
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
pcbnew.SaveBoard(g.PCB, board)
print("routed board saved:", g.PCB)
