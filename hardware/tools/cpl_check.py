"""Check the JLC CPL against the top-copper gerber: every placed part's pads must appear as F.Cu flashes at the
CPL frame's coordinates, the CPL point must be the pad-bbox centre and inside the board. Writes docs/cpl_check.png.
usage (KiCad python): cpl_check.py"""
import csv
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402
import pcbnew  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GBR = os.path.join(ROOT, "fab", "gerbers", D.PROJECT + "-F_Cu.gbr")
CPL = os.path.join(ROOT, "fab", "jlc", "cpl_jlc.csv")
OFFS = {r["Designator"]: r for r in csv.DictReader(open(os.path.join(ROOT, "fab", "jlc", "cpl_rotation_offsets.csv")))}

# --- F.Cu gerber: flash (D03) centres and region (G36/G37) bbox centres, in mm
txt = open(GBR).read()
m = re.search(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%", txt)
div = 10 ** int(m.group(2))
flashes, x, y, region, rpts = [], 0, 0, False, []
for line in txt.splitlines():
    if line.startswith("G36"):
        region, rpts = True, []
        continue
    if line.startswith("G37"):
        region = False
        if rpts:
            xs, ys = [p[0] for p in rpts], [p[1] for p in rpts]
            flashes.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
        continue
    mm = re.match(r"^(?:X(-?\d+))?(?:Y(-?\d+))?(?:I-?\d+J-?\d+)?D0?([123])\*", line)
    if mm:
        if mm.group(1) is not None:
            x = int(mm.group(1)) / div
        if mm.group(2) is not None:
            y = int(mm.group(2)) / div
        if region:
            rpts.append((x, y))
        elif mm.group(3) == "3":
            flashes.append((x, y))

board = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", D.PROJECT + ".kicad_pcb"))
ao = board.GetDesignSettings().GetAuxOrigin()
AOX, AOY = ao.x / 1e6, ao.y / 1e6
cpl = list(csv.DictReader(open(CPL)))
fails, lines = 0, []
svg = []
W, H = D.BOARD_W, D.BOARD_H
S = 12.0   # px per mm
def X(v): return 20 + v * S
def Y(v): return 20 + (H - v) * S     # CPL/gerber Y-up -> SVG
svg.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#1d3b2a" stroke="#ffd34d" stroke-width="2"/>' % (X(0), Y(H), W * S, H * S))
for fx, fy in flashes:
    svg.append('<circle cx="%.2f" cy="%.2f" r="1.6" fill="#c9a24a"/>' % (X(fx), Y(fy)))
for r in cpl:
    ref = r["Designator"]
    cx, cy, rot = float(r["Mid X"].rstrip("mm")), float(r["Mid Y"].rstrip("mm")), float(r["Rotation"])
    fp = board.FindFootprintByReference(ref)
    pads = [((p.GetPosition().x / 1e6 - AOX), (AOY - p.GetPosition().y / 1e6)) for p in fp.Pads() if p.IsOnLayer(pcbnew.F_Cu) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH]
    matched = sum(1 for px, py in pads if any(abs(px - fx) < 0.02 and abs(py - fy) < 0.02 for fx, fy in flashes))
    bbs = [p.GetBoundingBox() for p in fp.Pads()]
    bx = (min(b.GetLeft() for b in bbs) + max(b.GetRight() for b in bbs)) / 2e6 - AOX
    by = AOY - (min(b.GetTop() for b in bbs) + max(b.GetBottom() for b in bbs)) / 2e6
    d = math.hypot(cx - bx, cy - by)
    inside = 0 <= cx <= W and 0 <= cy <= H
    ok = inside and d < 0.01 and matched == len(pads)
    fails += not ok
    o = OFFS.get(ref, {})
    lines.append("%-4s %-5s at (%7.3f, %7.3f) rot %3g (KiCad %s + JLC %s)  pads on F.Cu gerber %d/%d  "
                 "offset from pad centre %.3f mm  inside board %s" % ("PASS" if ok else "FAIL", ref, cx, cy, rot,
                 o.get("KiCad rotation", "?"), o.get("JLC offset", "?"), matched, len(pads), d, inside))
    col = "#ff4040" if ok else "#ff00ff"
    a = math.radians(rot)
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#40c0ff" stroke-width="2"/>' %
               (X(cx), Y(cy), X(cx + 2.2 * math.cos(a)), Y(cy + 2.2 * math.sin(a))))
    svg.append('<path d="M%.1f %.1fh10M%.1f %.1fv10" stroke="%s" stroke-width="2"/>' % (X(cx) - 5, Y(cy), X(cx), Y(cy) - 5, col))
    svg.append('<text x="%.1f" y="%.1f" font-size="9" fill="#ffffff" font-family="Helvetica">%s</text>' % (X(cx) + 4, Y(cy) - 4, ref))
svg.append('<text x="20" y="%g" font-size="12" fill="#ffffff" font-family="Helvetica">CPL check: gold = F.Cu gerber pads, '
           'red cross = CPL Mid X/Y, blue tick = CPL rotation (0 = +X, CCW). Board %gx%g mm, origin bottom-left.</text>'
           % (H * S + 40, W, H))
w, h = W * S + 40, H * S + 52
out_svg = os.path.join(ROOT, "docs", "cpl_check.svg")
open(out_svg, "w").write('<svg xmlns="http://www.w3.org/2000/svg" width="%g" height="%g"><rect width="100%%" height="100%%" '
                         'fill="#000"/>%s</svg>' % (w, h, "".join(svg)))
subprocess.run(["rsvg-convert", "-b", "black", "-z", "2", out_svg, "-o", os.path.join(ROOT, "docs", "cpl_check.png")], check=True)
os.remove(out_svg)
open(os.path.join(ROOT, "docs", "cpl_check.txt"), "w").write("\n".join(lines) + "\n-> %d failure(s)\n" % fails)
print("\n".join(lines))
print("-> %d failure(s)" % fails)
