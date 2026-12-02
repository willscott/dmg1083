"""List GND fill islands (F/B) and which vias/pads tie them together; flags groups not joined to the main pour."""
import sys
import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
H = float(sys.argv[2])
o = b.GetDesignSettings().GetAuxOrigin()
OX, OY = o.x / 1e6, o.y / 1e6 - H
isl = []   # (layer, zone, idx, polyset)
for z in b.Zones():
    if z.GetNetname() == "GND" and not z.GetIsRuleArea():
        for L in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(L):
                fp = z.GetFilledPolysList(L)
                for i in range(fp.OutlineCount()):
                    isl.append((L, z, i, fp))
parent = list(range(len(isl)))


def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a


def union(a, c):
    parent[find(a)] = find(c)


def members(pt, layers):
    return [k for k, (L, z, i, fp) in enumerate(isl) if L in layers and fp.Contains(pt, i)]


for t in b.GetTracks():
    if t.GetNetname() != "GND":
        continue
    pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
    ls = (pcbnew.F_Cu, pcbnew.B_Cu) if t.GetClass() == "PCB_VIA" else (t.GetLayer(),)
    ks = [k for p in pts for k in members(p, ls)]
    for k in ks[1:]:
        union(ks[0], k)
for p in b.GetPads():
    if p.GetNetname() == "GND":
        ls = [L for L in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(L)]
        ks = members(p.GetPosition(), ls)
        for k in ks[1:]:
            union(ks[0], k)
groups = {}
for k in range(len(isl)):
    groups.setdefault(find(k), []).append(k)
big = max(groups.values(), key=lambda g: sum(isl[k][3].Outline(isl[k][2]).Area() for k in g))
for g in groups.values():
    if g is big:
        continue
    for k in g:
        L, z, i, fp = isl[k]
        bb = fp.Outline(i).BBox()
        pads = ["%s.%s" % (p.GetParentFootprint().GetReference(), p.GetNumber()) for p in b.GetPads()
                if p.GetNetname() == "GND" and p.IsOnLayer(L) and fp.Contains(p.GetPosition(), i)]
        print("ISOLATED", "F" if L == pcbnew.F_Cu else "B", z.GetZoneName() or "main",
              round(bb.GetX() / 1e6 - OX, 2), round(bb.GetY() / 1e6 - OY, 2), round(bb.GetWidth() / 1e6, 2),
              round(bb.GetHeight() / 1e6, 2), pads)
