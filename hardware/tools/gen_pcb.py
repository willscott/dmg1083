"""Generate kicad/dmg1083_driver.kicad_pcb: placement, nets, routing, zones, silk.

Run with KiCad's bundled Python (needs pcbnew).
"""
import heapq
import math
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402

import pcbnew  # noqa: E402

KI = os.path.expanduser("~/Applications/KiCad/KiCad.app/Contents/SharedSupport")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kicad"))
PCB = os.path.join(ROOT, D.PROJECT + ".kicad_pcb")
OX, OY = 50.0, 50.0  # board origin on the page
G = D.G
NM = 1e6
V = pcbnew.VECTOR2I
F, B = 0, 1
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)


def P(x, y):
    return V(int(round((x + OX) * NM)), int(round((y + OY) * NM)))


def sym_uuids():
    """reference -> symbol uuid from the generated schematic (for footprint paths)."""
    s = open(os.path.join(ROOT, D.PROJECT + ".kicad_sch")).read()
    out = {}
    for m in re.finditer(r'\(symbol \(lib_id "[^"]+"\) \(at [^)]*\) \(unit 1\)[^\n]*\(uuid "([0-9a-f-]+)"\)\n\(property "Reference" "([^"]+)"', s):
        out[m.group(2)] = m.group(1)
    return out


def load_fp(fpid):
    lib, name = fpid.split(":")
    if lib == "dmg1083":
        path = os.path.join(ROOT, "dmg1083.pretty")
    else:
        path = os.path.join(KI, "footprints", lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit("footprint not found: " + fpid)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


# reference designator positions (board x, y, angle, size)
REF_POS = {}
for _u, _c in (("U2", "C1"), ("U3", "C2"), ("U4", "C3")):
    _x, _y = D.PARTS[_c]["pos"][:2]
    REF_POS[_c] = (_x + 1.45, _y, 90, 0.8) if _c != "C3" else (_x - 0.9, _y + 2.6, 0, 0.8)
    REF_POS[_u] = (D.U_X[_u], D.U_Y, 0, 1.0)
REF_POS["R1"] = (D.PARTS["R1"]["pos"][0] + 1.45, D.PARTS["R1"]["pos"][1], 90, 0.8)
for _r in ("R2", "R3", "R4"):
    _x, _y = D.PARTS[_r]["pos"][:2]
    REF_POS[_r] = (_x - 1.27, _y, 90, 0.8)
REF_POS["J2"] = (D.PARTS["J2"]["pos"][0] - 4.4, D.PARTS["J2"]["pos"][1] - 1.0, 0, 0.8)
REF_POS["J1"] = (D.J1_ORIGIN[0] - 6.2, D.J1_ORIGIN[1] + 2.6, 0, 0.8)
REF_POS.update(getattr(D, "REF_POS", {}))


# ---------------------------------------------------------------------------
def read_netlist():
    """Parse the KiCad netlist exported from the schematic: {(ref,pin): netname}."""
    from sexpr import parse, findall, find
    nl = parse(open(os.path.join(ROOT, D.PROJECT + ".net")).read())
    out = {}
    for net in findall(find(nl, "nets"), "net"):
        name = find(net, "name")[1]
        for node in findall(net, "node"):
            out[(find(node, "ref")[1], find(node, "pin")[1])] = name
    return out


def check_netlist(nl):
    """design.CONN / NC must match the schematic netlist exactly."""
    errs = []
    seen = set()
    for (ref, pin), name in nl.items():
        if ref.startswith("#"):
            continue
        seen.add((ref, pin))
        want = D.CONN.get(ref, {}).get(pin)
        if name.startswith("unconnected-"):
            if (ref, pin) not in D.NC:
                errs.append("%s.%s unconnected in schematic" % (ref, pin))
        elif want is None or name.lstrip("/") != want:
            errs.append("%s.%s: sch %s vs design %s" % (ref, pin, name, want))
    for ref, m in D.CONN.items():
        for pin in m:
            if (ref, pin) not in seen:
                errs.append("%s.%s missing from schematic netlist" % (ref, pin))
    if errs:
        raise SystemExit("netlist mismatch:\n" + "\n".join(errs))


def setup_rules(board):
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    mm = lambda v: int(v * NM)  # noqa: E731
    ds.m_MinClearance = mm(0.15)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_ViasMinSize = mm(0.45)
    ds.m_ViasMinAnnularWidth = mm(0.13)
    ds.m_MinThroughDrill = mm(0.2)
    ds.m_CopperEdgeClearance = mm(0.3)
    ds.m_HoleClearance = mm(0.25)
    ds.m_HoleToHoleMin = mm(0.45)
    ds.m_MinResolvedSpokes = 1
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.15))
    nc.SetTrackWidth(mm(0.25))
    nc.SetViaDiameter(mm(0.6))
    nc.SetViaDrill(mm(0.3))


def build_board():
    board = pcbnew.NewBoard(PCB)
    setup_rules(board)
    uu = sym_uuids()
    nl = read_netlist()
    check_netlist(nl)

    nets = {}  # design name -> NETINFO
    pcbname = {}
    for (ref, pin), name in nl.items():
        if ref.startswith("#"):
            continue
        key = name if name.startswith("unconnected-") else name.lstrip("/")
        if key not in nets:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            nets[key] = ni

    fps = {}
    for ref, p in D.PARTS.items():
        fp = load_fp(p["fp"])
        fp.SetReference(ref)
        fp.SetValue(p["value"])
        x, y, rot = p["pos"]
        fp.SetPosition(P(x, y))
        fp.SetOrientationDegrees(rot)
        if ref in uu:
            fp.SetPath(pcbnew.KIID_PATH("/" + uu[ref]))
        flds = {"MPN": p["mpn"], "Assembly": "JLC SMT" if p["lcsc"] else "hand-solder"}
        if p["lcsc"]:
            flds["LCSC"] = p["lcsc"]
        for k, v in flds.items():
            fp.SetField(k, v)
            f = fp.GetField(k)
            f.SetVisible(False)
            f.SetLayer(pcbnew.F_Fab)
        if not p["lcsc"]:
            fp.SetExcludedFromPosFiles(True)
        if ref in getattr(D, "MODEL_3D", {}):   # stand-in 3D models for render only
            path, rot = D.MODEL_3D[ref]
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = path
            m.m_Rotation = pcbnew.VECTOR3D(0, 0, rot)
            fp.Models().clear()
            fp.Models().push_back(m)
        board.Add(fp)
        for pad in fp.Pads():
            key = nl.get((ref, pad.GetNumber()))
            if key:
                key = key if key.startswith("unconnected-") else key.lstrip("/")
                pad.SetNet(nets[key])
        fps[ref] = fp
        # tidy reference text
        rt = fp.Reference()
        rt.SetTextSize(V(int(0.8 * NM), int(0.8 * NM)))
        rt.SetTextThickness(int(0.12 * NM))
        if ref in REF_POS:
            rx, ry, rr, rs = REF_POS[ref]
            rt.SetPosition(P(rx, ry))
            rt.SetTextAngleDegrees(rr)
            rt.SetTextSize(V(int(rs * NM), int(rs * NM)))
            rt.SetTextThickness(int(0.15 * NM))
        if ref.startswith("H") or ref in getattr(D, "HIDE_REF", ()):
            rt.SetVisible(False)
    return board, nets, fps


def outline(board):
    pts = [(0, 0), (D.BOARD_W, 0), (D.BOARD_W, D.BOARD_H), (0, D.BOARD_H)]
    for i in range(4):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetStart(P(*pts[i]))
        s.SetEnd(P(*pts[(i + 1) % 4]))
        s.SetWidth(int(0.1 * NM))
        board.Add(s)


def text(board, s, x, y, size=1.0, rot=0, layer=pcbnew.F_SilkS, just=None, bold=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(P(x, y))
    t.SetLayer(layer)
    t.SetTextSize(V(int(size * NM), int(size * NM)))
    t.SetTextThickness(int(size * (0.2 if bold else 0.15) * NM))
    t.SetTextAngleDegrees(rot)
    if just == "left":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    elif just == "right":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)
    return t


def silk_line(board, x1, y1, x2, y2, w=0.15, layer=pcbnew.F_SilkS):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(layer)
    s.SetStart(P(x1, y1))
    s.SetEnd(P(x2, y2))
    s.SetWidth(int(w * NM))
    board.Add(s)


def silkscreen(board):
    """Plain labels only: board name/version/date, connector meaning, polarity, pin 1, button, LED."""
    tx, ty = getattr(D, "TITLE_XY", (77.5, 30.1))
    text(board, "DMG1083 driver %s" % D.REV, tx, ty, 1.0, bold=True)
    text(board, D.DATE, tx, ty + 2.0, 0.8)
    jx, jy = D.J1_ORIGIN
    text(board, "TILE DATA", jx + 19.0, jy - 6.9, 1.0, bold=True)
    text(board, "1", jx - 1.4, jy + 4.6, 0.8, bold=True)
    text(board, "20V PD / USB", 1.2, 26.9, 0.8, just="left", bold=True)
    j2x, j2y = D.PARTS["J2"]["pos"][:2]
    text(board, "TILE 5V OUT", j2x - 3.6, j2y + 2.2, 0.9, just="right", bold=True)
    text(board, "-", j2x, j2y - 7.3, 1.2, bold=True)
    text(board, "+", j2x + 5.08, j2y - 7.3, 1.2, bold=True)
    text(board, "BOOT", D.PARTS["SW2"]["pos"][0], D.PARTS["SW2"]["pos"][1] - 3.6, 0.8, bold=True)
    dx, dy = D.PARTS["D4"]["pos"][:2]
    text(board, "STATUS", dx - 1.5, dy - 1.6, 0.8)


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for k in range(n):
        x1, y1 = poly[k]
        x2, y2 = poly[(k + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _pt_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def in_zone(x, y, net):
    return any(n == net and point_in_poly(x, y, poly) for n, poly in D.zone_rects())


# ---------------------------------------------------------------------------
class Router:
    CLR = 0.2          # router clearance to pads (rules allow 0.15)
    HW = {"sig": 0.125, "pwr": 0.25, "via": 0.3}
    VIA_D, VIA_DRILL = 0.6, 0.3
    WIDTH = {"sig": 0.25, "pwr": 0.5}

    def __init__(self, board, nets):
        self.board = board
        self.nets = nets
        self.netcode = {n: ni.GetNetCode() for n, ni in nets.items()}
        self.nx = int(round(D.BOARD_W / G)) + 1
        self.ny = int(round(D.BOARD_H / G)) + 1
        nx, ny = self.nx, self.ny

        def grid(v=0, w=nx, h=ny):
            return [[[v] * h for _ in range(w)] for _ in range(2)]

        self.keep = {c: grid() for c in ("sig", "pwr", "via")}
        self.mkeep = {c: grid(0, nx - 1, ny - 1) for c in ("sig", "pwr")}
        self.inside = grid()       # net code if cell centre inside pad copper
        self.smd = [[False] * ny for _ in range(nx)]  # inside/near SMD copper (no via-in-pad)
        self.occ = grid()
        self.mocc = grid(0, nx - 1, ny - 1)
        self.novia = [[0] * ny for _ in range(nx)]
        self.tracks = []  # (net, layer, x1,y1,x2,y2 (cells), width)
        self.vias = []
        self.via_cells = {}
        self.zone_cells = {}
        self.stubs = []   # (net, x1, y1, x2, y2) in mm, F.Cu, width 0.25
        self._pads()
        self._fixed_vias()
        self._zones()
        for (bx0, by0, bx1, by1) in getattr(D, "NO_ROUTE_RECTS", []):   # e.g. under the WROOM body
            for i in range(max(0, int(bx0 / G)), min(self.nx, int(bx1 / G) + 1)):
                for j in range(max(0, int(by0 / G)), min(self.ny, int(by1 / G) + 1)):
                    if self.inside[F][i][j] <= 0:
                        for c in self.keep:
                            self.keep[c][F][i][j] = -1
                    self.smd[i][j] = True
        for fp in self.board.GetFootprints():   # no top-layer routing under the USB-C receptacle body
            if fp.GetReference() in getattr(D, "NO_ROUTE_UNDER", ()):
                bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
                x0, y0 = bb.GetX() / NM - OX, bb.GetY() / NM - OY
                x1, y1 = x0 + bb.GetWidth() / NM, y0 + bb.GetHeight() / NM
                for i in range(max(0, int(x0 / G)), min(self.nx, int(x1 / G) + 1)):
                    for j in range(max(0, int(y0 / G)), min(self.ny, int(y1 / G) + 1)):
                        if self.inside[F][i][j] <= 0:
                            for c in self.keep:
                                self.keep[c][F][i][j] = -1
        self.esc = {}
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                n = pad.GetNetCode()
                if n <= 0 or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    continue
                key = (fp.GetReference(), pad.GetNumber())
                if key in getattr(D, "ESCAPES", {}):
                    self.esc[(fp.GetReference(), pad.GetNumber())] = self.escape(pad, n)
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                n = pad.GetNetCode()
                if (n <= 0 or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or pad.GetNetname().startswith("unconnected")
                        or (fp.GetReference(), pad.GetNumber()) in self.esc
                        or (fp.GetReference(), pad.GetNumber()) in getattr(D, "PADS_DONE", set())):
                    continue
                c = pad.GetPosition()
                if self.pad_cells(pad, n) or in_zone(c.x / NM - OX, c.y / NM - OY, pad.GetNetname().lstrip("/")):
                    continue
                if any(math.hypot(c.x / NM - OX - pts[0][0], c.y / NM - OY - pts[0][1]) < 0.05
                       for _, pts in getattr(D, "FIXED_TRACKS", [])):
                    continue  # pad already served by a fixed track
                self.esc[(fp.GetReference(), pad.GetNumber())] = self.escape(pad, n)
        for t in list(getattr(D, "FIXED_TRACKS", [])) + list(getattr(D, "USB_TRACKS", [])):
            net, pts = t[0], t[1]
            w = t[2] if len(t) > 2 else 0.25
            L = B if (len(t) > 3 and t[3] == "B") else F
            n = self.netcode[net]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                self.stubs.append((n, x1, y1, x2, y2, w, L))
                self._reserve_stub(n, x1, y1, x2, y2, w, L)
        # virtual start cells for nets whose pads are served by fixed traces
        self.virtual = {}
        for net, cells in getattr(D, "VIRTUAL_CELLS", {}).items():
            n = self.netcode[net]
            for lay, x, y in cells:
                i, j = int(round(x / G)), int(round(y / G))
                LL = B if lay == "B" else F
                self.occ[LL][i][j] = n
                for c in self.keep:
                    self.keep[c][LL][i][j] = n
                self.virtual.setdefault(n, []).append((LL, i, j))
        # footprint rule areas (WROOM antenna keep-out): no tracks / vias
        for fp in self.board.GetFootprints():
            for zz in fp.Zones():
                if not zz.GetIsRuleArea():
                    continue
                bb = zz.GetBoundingBox()
                x0, y0 = bb.GetX() / NM - OX - 0.3, bb.GetY() / NM - OY - 0.3
                x1, y1 = x0 + bb.GetWidth() / NM + 0.6, y0 + bb.GetHeight() / NM + 0.6
                for i in range(max(0, int(x0 / G)), min(self.nx, int(x1 / G) + 2)):
                    for j in range(max(0, int(y0 / G)), min(self.ny, int(y1 / G) + 2)):
                        for LL in (F, B):
                            for c in self.keep:
                                self.keep[c][LL][i][j] = -1
                        self.smd[i][j] = True

    def _fixed_vias(self):
        """Manual GND stitching vias (design.GND_VIAS): obstacles for other nets."""
        vl = [("GND", x, y, 0.6) for (x, y) in D.GND_VIAS] + [(v[0], v[1], v[2], v[3]) for v in getattr(D, "USB_VIAS", [])]
        for (vnet, vx, vy, vd) in vl:
            gnd = self.netcode[vnet]
            for i in range(max(0, int((vx - 2) / G)), min(self.nx, int((vx + 2) / G) + 2)):
                for j in range(max(0, int((vy - 2) / G)), min(self.ny, int((vy + 2) / G) + 2)):
                    d = math.hypot(i * G - vx, j * G - vy)
                    for c, hw in self.HW.items():
                        if d < vd / 2 + hw + self.CLR:
                            for L in (F, B):
                                self._merge(self.keep[c], L, i, j, gnd)
                    if d < 1.0:
                        self.smd[i][j] = True
                    if i < self.nx - 1 and j < self.ny - 1:
                        dm = math.hypot((i + 0.5) * G - vx, (j + 0.5) * G - vy)
                        for c in ("sig", "pwr"):
                            if dm < vd / 2 + self.HW[c] + self.CLR:
                                for L in (F, B):
                                    self._merge(self.mkeep[c], L, i, j, gnd)

    def _zones(self):
        """Power copper polygons: cells inside belong to that net."""
        for net, poly in getattr(D, "B_ZONES", []):
            n = self.netcode[net]
            cells = self.zone_cells.setdefault(n, set())
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            for i in range(max(0, int(min(xs) / G)), min(self.nx, int(max(xs) / G) + 2)):
                for j in range(max(0, int(min(ys) / G)), min(self.ny, int(max(ys) / G) + 2)):
                    if point_in_poly(i * G, j * G, poly):
                        for c in self.keep:
                            if self.keep[c][B][i][j] in (0, n):
                                self.keep[c][B][i][j] = n
                        if self.keep["sig"][B][i][j] == n:
                            cells.add((B, i, j))
                    if i < self.nx - 1 and j < self.ny - 1 and point_in_poly((i + 0.5) * G, (j + 0.5) * G, poly):
                        for c in ("sig", "pwr"):
                            if self.mkeep[c][B][i][j] in (0, n):
                                self.mkeep[c][B][i][j] = n
        for net, poly in D.zone_rects():
            n = self.netcode[net]
            cells = self.zone_cells.setdefault(n, set())
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            for i in range(max(0, int(min(xs) / G) - 2), min(self.nx, int(max(xs) / G) + 3)):
                for j in range(max(0, int(min(ys) / G) - 2), min(self.ny, int(max(ys) / G) + 3)):
                    if point_in_poly(i * G, j * G, poly):
                        for c in self.keep:
                            if self.keep[c][F][i][j] in (0, n):
                                self.keep[c][F][i][j] = n
                        if self.keep["sig"][F][i][j] == n:
                            cells.add((F, i, j))
                        self.smd[i][j] = self.smd[i][j] or net != "GND"
                    # no foreign vias hugging a power polygon (their clearance would pinch the fill)
                    if any(point_in_poly(i * G + ddx, j * G + ddy, poly)
                           for ddx, ddy in ((0.65, 0), (-0.65, 0), (0, 0.65), (0, -0.65),
                                            (0.46, 0.46), (-0.46, 0.46), (0.46, -0.46), (-0.46, -0.46))):
                        if self.novia[i][j] in (0, n):
                            self.novia[i][j] = n
                        else:
                            self.novia[i][j] = -2
                    if i < self.nx - 1 and j < self.ny - 1 and point_in_poly((i + 0.5) * G, (j + 0.5) * G, poly):
                        for c in ("sig", "pwr"):
                            if self.mkeep[c][F][i][j] in (0, n):
                                self.mkeep[c][F][i][j] = n

    # -- static obstacles ---------------------------------------------------
    @staticmethod
    def _merge(arr, L, i, j, code):
        cur = arr[L][i][j]
        if cur == 0:
            arr[L][i][j] = code
        elif cur != code:
            arr[L][i][j] = -1

    def _pads(self):
        nx, ny = self.nx, self.ny
        for i in range(nx):
            for j in range(ny):
                if i in (0, nx - 1) or j in (0, ny - 1):
                    for c in self.keep:
                        for L in (F, B):
                            self.keep[c][L][i][j] = -1
        for fp in self.board.GetFootprints():
            ref = fp.GetReference()
            for pad in fp.Pads():
                code = pad.GetNetCode() if pad.GetNetCode() > 0 else -1
                layers = [L for L in (F, B) if pad.IsOnLayer(LAYERS[L])]
                if not layers:  # NPTH: block on both layers
                    layers = [F, B]
                bb = pad.GetBoundingBox()
                extra = 0.0
                if ref.startswith("H"):
                    code = -1
                    extra = 1.6  # M3 screw head / standoff keep-out
                elif pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    extra = 0.25  # copper keep-out ring around small NPTH pegs
                x0 = (bb.GetX() / NM - OX)
                y0 = (bb.GetY() / NM - OY)
                x1 = x0 + bb.GetWidth() / NM
                y1 = y0 + bb.GetHeight() / NM
                m = max(self.HW.values()) + self.CLR + extra + 0.1
                is_smd = pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
                for i in range(max(0, int((x0 - m) / G)), min(nx, int((x1 + m) / G) + 2)):
                    for j in range(max(0, int((y0 - m) / G)), min(ny, int((y1 + m) / G) + 2)):
                        pt = P(i * G, j * G)
                        ins = pad.HitTest(pt, 0) and code > 0
                        for L in layers:
                            if ins:
                                self._merge(self.inside, L, i, j, code)
                        if is_smd and pad.HitTest(pt, int((self.HW["via"] + 0.1) * NM)):
                            self.smd[i][j] = True
                        if (not is_smd) and pad.HitTest(pt, int(0.75 * NM)):
                            self.smd[i][j] = True  # keep via drills clear of pad drills
                        for c, hw in self.HW.items():
                            if pad.HitTest(pt, int((hw + self.CLR + extra) * NM)):
                                for L in layers:
                                    self._merge(self.keep[c], L, i, j, code)
                        if i < nx - 1 and j < ny - 1:
                            mp = P((i + 0.5) * G, (j + 0.5) * G)
                            for c in ("sig", "pwr"):
                                if pad.HitTest(mp, int((self.HW[c] + self.CLR + extra) * NM)):
                                    for L in layers:
                                        self._merge(self.mkeep[c], L, i, j, code)
        # board edge squares
        for i in range(nx - 1):
            for j in range(ny - 1):
                if i == 0 or j == 0 or i == nx - 2 or j == ny - 2:
                    for c in ("sig", "pwr"):
                        for L in (F, B):
                            self.mkeep[c][L][i][j] = -1

    def pad_cells(self, pad, code):
        out = []
        layers = [L for L in (F, B) if pad.IsOnLayer(LAYERS[L])]
        bb = pad.GetBoundingBox()
        x0, y0 = bb.GetX() / NM - OX, bb.GetY() / NM - OY
        x1, y1 = x0 + bb.GetWidth() / NM, y0 + bb.GetHeight() / NM
        for i in range(int(x0 / G), int(x1 / G) + 2):
            for j in range(int(y0 / G), int(y1 / G) + 2):
                if 0 <= i < self.nx and 0 <= j < self.ny and pad.HitTest(P(i * G, j * G), 0):
                    for L in layers:
                        if self.inside[L][i][j] == code and self.keep["sig"][L][i][j] == code:
                            out.append((L, i, j))
        return out

    def _seg_clear(self, x1, y1, x2, y2, n, ignore_pad):
        """True if a 0.25 mm F.Cu segment keeps >=0.17 mm from other-net copper."""
        L = math.hypot(x2 - x1, y2 - y1)
        k = max(2, int(L / 0.04))
        pts = [(x1 + (x2 - x1) * t / k, y1 + (y2 - y1) * t / k) for t in range(k + 1)]
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetCode() == n or not pad.IsOnLayer(pcbnew.F_Cu):
                    continue
                c = pad.GetPosition()
                if math.hypot(c.x / NM - OX - x1, c.y / NM - OY - y1) > 4:
                    continue
                for (px, py) in pts:
                    if pad.HitTest(P(px, py), int((0.125 + 0.17) * NM)):
                        return False
        for (m, a1, b1, a2, b2, _w, _L) in self.stubs:
            if m == n:
                continue
            for (px, py) in pts:
                if _pt_seg(px, py, a1, b1, a2, b2) < 0.25 + 0.17:
                    return False
        for net, poly in D.zone_rects():
            if self.netcode[net] != n:
                for (px, py) in pts:
                    if point_in_poly(px, py, poly):
                        return False
        return True

    def _reserve_stub(self, n, x1, y1, x2, y2, w=0.25, L=F):
        h = w / 2
        for i in range(max(0, int(min(x1, x2) / G) - 3), min(self.nx, int(max(x1, x2) / G) + 4)):
            for j in range(max(0, int(min(y1, y2) / G) - 3), min(self.ny, int(max(y1, y2) / G) + 4)):
                d = _pt_seg(i * G, j * G, x1, y1, x2, y2)
                for c, hw in self.HW.items():
                    if d < h + hw + 0.17:
                        self._merge(self.keep[c], L, i, j, n)
                if d < h + 0.3 + 0.17:
                    self.smd[i][j] = True
                if i < self.nx - 1 and j < self.ny - 1:
                    dm = _pt_seg((i + 0.5) * G, (j + 0.5) * G, x1, y1, x2, y2)
                    for c in ("sig", "pwr"):
                        if dm < h + self.HW[c] + 0.17:
                            self._merge(self.mkeep[c], L, i, j, n)

    def escape(self, pad, n):
        key = (pad.GetParentFootprint().GetReference(), pad.GetNumber())
        if key in getattr(D, "ESCAPES", {}):
            pts = D.ESCAPES[key]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                self.stubs.append((n, x1, y1, x2, y2, 0.25, F))
                self._reserve_stub(n, x1, y1, x2, y2)
            i, j = int(round(pts[-1][0] / G)), int(round(pts[-1][1] / G))
            self.occ[F][i][j] = n
            for c in self.keep:
                self.keep[c][F][i][j] = n
            if key in getattr(D, "ESCAPE_VIAS", set()):
                self.vias.append((n, i, j))
                self.via_cells[(i, j)] = n
                self.occ[B][i][j] = n
                for c in self.keep:
                    self.keep[c][B][i][j] = n
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (0, 0)):
                    self.novia[i + di][j + dj] = -2
                for LL in (F, B):
                    for si, sj in ((i - 1, j - 1), (i, j - 1), (i - 1, j), (i, j)):
                        if self.mocc[LL][si][sj] == 0:
                            self.mocc[LL][si][sj] = n
                return [(B, i, j)]
            return [(F, i, j)]
        return self._escape_auto(pad, n)

    def _escape_auto(self, pad, n):
        """Stub from a small SMD pad (no grid point inside) to a nearby legal grid cell."""
        c = pad.GetPosition()
        px, py = c.x / NM - OX, c.y / NM - OY
        fc = pad.GetParentFootprint().GetPosition()
        ox, oy = px - (fc.x / NM - OX), py - (fc.y / NM - OY)
        sz = pad.GetBoundingBox()
        hwx, hwy = sz.GetWidth() / NM / 2, sz.GetHeight() / NM / 2
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        dirs.sort(key=lambda d: -(d[0] * ox + d[1] * oy))
        for dx, dy in dirs:
            ex = px + dx * (hwx + 0.3)
            ey = py + dy * (hwy + 0.3)
            cands = []
            for i in range(int(ex / G) - 2, int(ex / G) + 3):
                for j in range(int(ey / G) - 2, int(ey / G) + 3):
                    if not (0 < i < self.nx - 1 and 0 < j < self.ny - 1):
                        continue
                    gx, gy = i * G, j * G
                    if (gx - px) * dx + (gy - py) * dy < (hwx if dx else hwy):
                        continue  # must lie beyond the pad edge
                    if math.hypot(gx - ex, gy - ey) > 1.0:
                        continue
                    if not self.ok_cell(F, i, j, n, "sig"):
                        continue
                    cands.append((math.hypot(gx - ex, gy - ey), i, j))
            for _, i, j in sorted(cands):
                gx, gy = i * G, j * G
                if self._seg_clear(px, py, ex, ey, n, pad) and self._seg_clear(ex, ey, gx, gy, n, pad):
                    self.stubs.append((n, px, py, ex, ey, 0.25, F))
                    self.stubs.append((n, ex, ey, gx, gy, 0.25, F))
                    self.occ[F][i][j] = n
                    self._reserve_stub(n, px, py, ex, ey)
                    self._reserve_stub(n, ex, ey, gx, gy)
                    return [(F, i, j)]
        return []

    # -- dynamic checks -----------------------------------------------------
    def ok_cell(self, L, i, j, n, cls):
        k = self.keep[cls][L][i][j]
        if k != 0 and k != n:
            return False
        o = self.occ[L][i][j]
        if o != 0 and o != n:
            return False
        if cls == "pwr":
            for si, sj in ((i - 1, j - 1), (i, j - 1), (i - 1, j), (i, j)):
                if 0 <= si < self.nx - 1 and 0 <= sj < self.ny - 1:
                    mo = self.mocc[L][si][sj]
                    if mo != 0 and mo != n:
                        return False
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = i + di, j + dj
                if 0 <= a < self.nx and 0 <= b < self.ny and (a, b) in self.via_cells and self.via_cells[(a, b)] != n:
                    return False
        return True

    def ok_diag(self, L, i, j, a, b, n, cls):
        si, sj = min(i, a), min(j, b)
        k = self.mkeep[cls][L][si][sj]
        if k != 0 and k != n:
            return False
        mo = self.mocc[L][si][sj]
        if mo != 0 and mo != n:
            return False
        if cls == "pwr":
            for (ci, cj) in ((i, b), (a, j)):
                o = self.occ[L][ci][cj]
                if o != 0 and o != n:
                    return False
        return True

    def ok_via(self, i, j, n):
        if self.smd[i][j]:
            return False
        nv = self.novia[i][j]
        if nv != 0 and nv != n:
            return False
        for L in (F, B):
            k = self.keep["via"][L][i][j]
            if k != 0 and k != n:
                return False
            o = self.occ[L][i][j]
            if o != 0 and o != n:
                return False
            for si, sj in ((i - 1, j - 1), (i, j - 1), (i - 1, j), (i, j)):
                mo = self.mocc[L][si][sj]
                if mo != 0 and mo != n:
                    return False
        return True

    # -- search ---------------------------------------------------------------
    DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]

    def astar(self, n, cls, sources, targets=None, to_bottom=False, max_exp=int(os.environ.get("MAX_EXP", "3000000")), allow_vias=True):
        tset = set(targets or [])
        if tset:
            tx0 = min(t[1] for t in tset)
            tx1 = max(t[1] for t in tset)
            ty0 = min(t[2] for t in tset)
            ty1 = max(t[2] for t in tset)

        def h(i, j):
            if to_bottom or not tset:
                return 0.0
            dx = max(tx0 - i, 0, i - tx1)
            dy = max(ty0 - j, 0, j - ty1)
            return max(dx, dy) + 0.414 * min(dx, dy)

        LAYER_COST = (1.0, float(os.environ.get("B_COST", "2.0")))
        VIA_COST = 12.0
        TURN = 0.4
        openh = []
        best = {}
        parent = {}
        for s in sources:
            st = (s[0], s[1], s[2], 8)
            best[st] = 0.0
            parent[st] = None
            heapq.heappush(openh, (h(s[1], s[2]), 0.0, st))
        exp = 0
        while openh:
            f, g, st = heapq.heappop(openh)
            if best.get(st, 1e18) < g - 1e-9:
                continue
            L, i, j, d = st
            if (to_bottom and L == B) or ((L, i, j) in tset and not to_bottom):
                path = []
                while st is not None:
                    path.append(st[:3])
                    st = parent[st]
                return path[::-1]
            exp += 1
            if exp > max_exp:
                return None
            for di_, (di, dj) in enumerate(self.DIRS):
                a, b = i + di, j + dj
                if not (0 <= a < self.nx and 0 <= b < self.ny):
                    continue
                if (L, a, b) not in tset and not self.ok_cell(L, a, b, n, cls):
                    continue
                if (L, a, b) in tset and not self.ok_cell(L, a, b, n, cls):
                    continue
                diag = di != 0 and dj != 0
                if diag and not self.ok_diag(L, i, j, a, b, n, cls):
                    continue
                step = (1.4142 if diag else 1.0) * LAYER_COST[L]
                if d != 8 and d != di_:
                    step += TURN
                ng = g + step
                ns = (L, a, b, di_)
                if ng < best.get(ns, 1e18) - 1e-9:
                    best[ns] = ng
                    parent[ns] = st
                    heapq.heappush(openh, (ng + h(a, b), ng, ns))
            if allow_vias and self.ok_via(i, j, n):
                ol = 1 - L
                ns = (ol, i, j, 8)
                ng = g + VIA_COST
                if ng < best.get(ns, 1e18) - 1e-9:
                    best[ns] = ng
                    parent[ns] = st
                    heapq.heappush(openh, (ng + h(i, j), ng, ns))
        return None

    def commit(self, n, cls, path):
        for k, (L, i, j) in enumerate(path):
            self.occ[L][i][j] = n
            if cls == "pwr":
                for si, sj in ((i - 1, j - 1), (i, j - 1), (i - 1, j), (i, j)):
                    if 0 <= si < self.nx - 1 and 0 <= sj < self.ny - 1 and self.mocc[L][si][sj] == 0:
                        self.mocc[L][si][sj] = n
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    a, b = i + di, j + dj
                    if 0 <= a < self.nx and 0 <= b < self.ny and self.novia[a][b] == 0:
                        self.novia[a][b] = n
            if k == 0:
                continue
            pL, pi, pj = path[k - 1]
            if pL != L:  # via
                self.vias.append((n, i, j))
                self.via_cells[(i, j)] = n
                for LL in (F, B):
                    self.occ[LL][i][j] = n
                    for si, sj in ((i - 1, j - 1), (i, j - 1), (i - 1, j), (i, j)):
                        if self.mocc[LL][si][sj] == 0:
                            self.mocc[LL][si][sj] = n
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    self.novia[i + di][j + dj] = -2  # no via of any net next to a via
                self.novia[i][j] = -2
                continue
            if pi != i and pj != j:
                self.mocc[L][min(pi, i)][min(pj, j)] = n
                if cls == "pwr":
                    self.occ[L][pi][j] = self.occ[L][pi][j] or n
                    self.occ[L][i][pj] = self.occ[L][i][pj] or n
            self.tracks.append((n, L, pi, pj, i, j, self.WIDTH[cls]))

    # -- nets -------------------------------------------------------------
    def route_net(self, name, cls="sig"):
        n = self.netcode[name]
        done = getattr(D, "PADS_DONE", set())
        pads = [p for p in self.board.GetPads() if p.GetNetCode() == n
                and (p.GetParentFootprint().GetReference(), p.GetNumber()) not in done]
        cells = {id(p): self.pad_cells(p, n) for p in pads}
        for p in pads:
            pk = (p.GetParentFootprint().GetReference(), p.GetNumber())
            if pk in getattr(D, "ESCAPES", {}) or not cells[id(p)]:
                cells[id(p)] = self.esc.get(pk, [])
            if not cells[id(p)] and not in_zone(p.GetPosition().x / NM - OX, p.GetPosition().y / NM - OY, name):
                raise SystemExit("pad %s.%s of %s has no reachable grid cell" % (p.GetParentFootprint().GetReference(), p.GetNumber(), name))
        zc = self.zone_cells.get(n, set()) | set(self.virtual.get(n, []))
        if zc:
            tree = set(zc)
            todo = [p for p in pads if not in_zone(p.GetPosition().x / NM - OX, p.GetPosition().y / NM - OY, name)]
        else:
            tree = set(cells[id(pads[0])])
            todo = pads[1:]
        while todo:
            def dist(p):
                pc = cells[id(p)][0]
                return min(abs(pc[1] - t[1]) + abs(pc[2] - t[2]) for t in tree)
            todo.sort(key=dist)
            p = todo.pop(0)
            path = self.astar(n, cls, list(tree), cells[id(p)])
            if path is None:
                return False
            self.commit(n, cls, path)
            tree |= set(path)
            tree |= set(cells[id(p)])
        return True

    def route_gnd_stub(self, pad):
        n = pad.GetNetCode()
        src = self.pad_cells(pad, n) or self.esc.get((pad.GetParentFootprint().GetReference(), pad.GetNumber()), [])
        if not src:
            return False
        path = self.astar(n, "sig", src, to_bottom=True, max_exp=300000)
        if path is None:
            return False
        self.commit(n, "sig", path)
        return True

    # -- output -----------------------------------------------------------
    def emit(self):
        # merge collinear runs
        segs = {}
        for t in self.tracks:
            segs.setdefault((t[0], t[1], t[6]), []).append(t)
        count = 0
        for (n, L, w), lst in segs.items():
            # build adjacency of unit steps and merge straight chains
            edges = set()
            for t in lst:
                a, b = (t[2], t[3]), (t[4], t[5])
                edges.add((min(a, b), max(a, b)))
            adj = {}
            for a, b in edges:
                adj.setdefault(a, []).append(b)
                adj.setdefault(b, []).append(a)
            used = set()
            for a, b in sorted(edges):
                if (a, b) in used:
                    continue
                used.add((a, b))
                d = (b[0] - a[0], b[1] - a[1])
                start, end = a, b
                # extend forward
                while True:
                    nxt = (end[0] + d[0], end[1] + d[1])
                    e = (min(end, nxt), max(end, nxt))
                    if e in edges and e not in used and len(adj[end]) == 2:
                        used.add(e)
                        end = nxt
                    else:
                        break
                while True:
                    prv = (start[0] - d[0], start[1] - d[1])
                    e = (min(start, prv), max(start, prv))
                    if e in edges and e not in used and len(adj[start]) == 2:
                        used.add(e)
                        start = prv
                    else:
                        break
                tr = pcbnew.PCB_TRACK(self.board)
                tr.SetStart(P(start[0] * G, start[1] * G))
                tr.SetEnd(P(end[0] * G, end[1] * G))
                tr.SetWidth(int(w * NM))
                tr.SetLayer(LAYERS[L])
                tr.SetNetCode(n)
                self.board.Add(tr)
                count += 1
        for (n, x1, y1, x2, y2, w, L) in self.stubs:
            tr = pcbnew.PCB_TRACK(self.board)
            tr.SetStart(P(x1, y1))
            tr.SetEnd(P(x2, y2))
            tr.SetWidth(int(w * NM))
            tr.SetLayer(LAYERS[L])
            tr.SetNetCode(n)
            self.board.Add(tr)
        for n, i, j in self.vias:
            v = pcbnew.PCB_VIA(self.board)
            v.SetPosition(P(i * G, j * G))
            v.SetWidth(int(self.VIA_D * NM))
            v.SetDrill(int(self.VIA_DRILL * NM))
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNetCode(n)
            self.board.Add(v)
        return count, len(self.vias)


def net_order():
    sig = []
    for name, gpio, tpin, u in D.SIGNALS:
        sig.append(name + "_3V3")
        if name in D.SERIES_R:
            sig += [name + "_BUF", name + "_5V"]
        else:
            sig.append(name + "_5V")
    return sig + ["BUF_OE", "GPIO11", "GPIO12", "GPIO13", "+3V3"]


def hpwl(board, netcode):
    ps = [p.GetPosition() for p in board.GetPads() if p.GetNetCode() == netcode]
    xs = [p.x for p in ps]
    ys = [p.y for p in ps]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def route_all(board, nets, order_override=None, attempts=int(os.environ.get("ROUTE_ATTEMPTS", "12"))):
    fixed = {t[0] for t in getattr(D, "FIXED_TRACKS", []) if t[0] != "GND"}
    sigs = [n for n in nets if n not in ("GND", "+5V", "VBUS", "SW_LOGIC", "+3V3") and n not in fixed
            and not n.startswith("unconnected")]
    order = order_override or sorted(sigs, key=lambda s: hpwl(board, nets[s].GetNetCode()))
    first = [n for n in getattr(D, "ROUTE_FIRST", []) if n in order]
    order = first + [o for o in order if o not in first]
    best = None
    for att in range(attempts):
        r = Router(board, nets)
        r.via_cells = {}
        failed = []
        for name, cls in [("VBUS", "pwr"), ("SW_LOGIC", "pwr")]:
            if not r.route_net(name, cls):
                failed.append(name)
        for name in order:
            if not r.route_net(name):
                failed.append(name)
        for name in ("+5V", "+3V3"):      # supplies last: wide if there is room, else standard width
            if not r.route_net(name, "pwr") and not r.route_net(name, "sig"):
                failed.append(name)
        if not failed:
            gnd = nets["GND"].GetNetCode()
            bad = []
            for p in board.GetPads():
                if p.GetNetCode() == gnd and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    if in_zone(p.GetPosition().x / NM - OX, p.GetPosition().y / NM - OY, "GND"):
                        continue
                    if (p.GetParentFootprint().GetReference(), p.GetNumber()) in getattr(D, "PADS_DONE", set()):
                        continue
                    if any(math.hypot(p.GetPosition().x / NM - OX - pts[0][0], p.GetPosition().y / NM - OY - pts[0][1]) < 0.05
                           for _, pts in getattr(D, "FIXED_TRACKS", [])):
                        continue
                    if not r.route_gnd_stub(p):
                        bad.append("%s.%s" % (p.GetParentFootprint().GetReference(), p.GetNumber()))
            if bad:
                print("GND stub vias skipped (rely on F.Cu GND pour, DRC checks):", bad)
        print("attempt %d: failed %s" % (att, failed))
        if not failed:
            return r
        if best is None or len(failed) < best[0]:
            best = (len(failed), r)
        # promote failed nets to the front
        import random
        random.seed(att)
        head = [f for f in failed if f in order][:6]
        rest = [o for o in order if o not in head]
        if att % 3 == 2:
            random.shuffle(rest)
        order = head + rest
    if os.environ.get("ROUTE_DEBUG"):
        return best[1]
    raise SystemExit("routing failed")


POUR_CLR = 0.3      # v0.9: clearance around the VBUS / tile-5V / SW (and B power) pours


def zones(board, nets):
    def zone(layer, priority):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNetCode(nets["GND"].GetNetCode())
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(int(0.25 * NM))
        z.SetMinThickness(int(0.25 * NM))
        z.SetThermalReliefGap(int(0.4 * NM))
        z.SetThermalReliefSpokeWidth(int(0.5 * NM))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in [(0.3, 0.3), (D.BOARD_W - 0.3, 0.3), (D.BOARD_W - 0.3, D.BOARD_H - 0.3), (0.3, D.BOARD_H - 0.3)]:
            ol.Append(P(x, y))
        board.Add(z)
        return z

    zone(pcbnew.B_Cu, 1)
    zf = zone(pcbnew.F_Cu, 0)
    del zf
    # power copper (F.Cu), solid pad connections
    for k, (net, poly) in enumerate(D.zone_rects()):
        z = pcbnew.ZONE(board)
        z.SetLayer(pcbnew.F_Cu)
        z.SetNetCode(nets[net].GetNetCode())
        z.SetAssignedPriority(5 + k)
        z.SetLocalClearance(int(POUR_CLR * NM))
        z.SetMinThickness(int(0.25 * NM))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetZoneName("power " + net)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in poly:
            ol.Append(P(x, y))
        board.Add(z)
    for k, (net, poly) in enumerate(getattr(D, "B_ZONES", [])):
        z = pcbnew.ZONE(board)
        z.SetLayer(pcbnew.B_Cu)
        z.SetNetCode(nets[net].GetNetCode())
        z.SetAssignedPriority(20 + k)
        z.SetLocalClearance(int(POUR_CLR * NM))
        z.SetMinThickness(int(0.25 * NM))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetZoneName("power B " + net)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in poly:
            ol.Append(P(x, y))
        board.Add(z)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.F_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    # (the WROOM-1 footprint carries its own antenna keep-out rule area)
    # M3 holes: no copper within 3.2 mm (screw head / standoff)
    for hx, hy in D.HOLES:
        kh = pcbnew.ZONE(board)
        kh.SetIsRuleArea(True)
        kh.SetDoNotAllowZoneFills(True)
        kh.SetDoNotAllowTracks(True)
        kh.SetDoNotAllowVias(True)
        kh.SetDoNotAllowPads(False)
        kh.SetDoNotAllowFootprints(False)
        kh.SetLayerSet(ls)
        o = kh.Outline()
        o.NewOutline()
        for a in range(32):
            t = 2 * math.pi * a / 32
            o.Append(P(hx + 3.2 * math.cos(t), hy + 3.2 * math.sin(t)))
        kh.SetZoneName("M3 keep-out")
        board.Add(kh)
    # small NPTH holes (USB-C pegs): copper keep-out
    for fp in board.GetFootprints():
        if fp.GetReference().startswith("H"):
            continue
        for pad in fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                c = pad.GetPosition()
                r = pad.GetDrillSize().x / NM / 2 + 0.35
                kn = pcbnew.ZONE(board)
                kn.SetIsRuleArea(True)
                kn.SetDoNotAllowZoneFills(True)
                kn.SetDoNotAllowTracks(True)
                kn.SetDoNotAllowVias(True)
                kn.SetDoNotAllowPads(False)
                kn.SetDoNotAllowFootprints(False)
                kn.SetLayerSet(ls)
                o = kn.Outline()
                o.NewOutline()
                for a in range(16):
                    t = 2 * math.pi * a / 16
                    o.Append(V(int(c.x + r * NM * math.cos(t)), int(c.y + r * NM * math.sin(t))))
                board.Add(kn)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())


def main():
    t0 = time.time()
    board, nets, fps = build_board()
    outline(board)
    silkscreen(board)
    board.GetDesignSettings().SetAuxOrigin(P(0, D.BOARD_H))
    # 1:1 print check: 50 mm scale bar on Dwgs.User (not fabricated)
    silk_line(board, 0, -5.0, 50.0, -5.0, 0.3, pcbnew.Dwgs_User)
    for xx in (0, 10, 20, 30, 40, 50):
        silk_line(board, xx, -6.0, xx, -4.0, 0.2, pcbnew.Dwgs_User)
    text(board, "Print at 100% / actual size: this bar must measure 50.0 mm", 25.0, -8.0, 1.5, layer=pcbnew.Dwgs_User)
    text(board, "Set the DevKit on the two socket rows (pads 1 = square)", 25.0, D.BOARD_H + 4.0, 1.5, layer=pcbnew.Dwgs_User)
    for (vnet, vx, vy, vd, vdr) in [("GND", x, y, 0.6, 0.3) for (x, y) in D.GND_VIAS] + list(getattr(D, "USB_VIAS", [])):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(P(vx, vy))
        v.SetWidth(int(vd * NM))
        v.SetDrill(int(vdr * NM))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNetCode(nets[vnet].GetNetCode())
        board.Add(v)
    for pad in fps["J2"].Pads():   # tile current: no thermal spokes on the output terminal
        pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    if "--place-only" not in sys.argv:
        r = route_all(board, nets)
        nt, nv = r.emit()
        print("tracks %d vias %d (%.1fs)" % (nt, nv, time.time() - t0))
    zones(board, nets)
    pcbnew.SaveBoard(PCB, board)
    print("saved", PCB)


if __name__ == "__main__":
    main()
