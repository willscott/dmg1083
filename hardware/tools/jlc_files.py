"""Write JLCPCB BOM + CPL (from kicad-cli pos export) and the hand-solder parts list."""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
JLC = os.path.join(ROOT, "fab", "jlc")

FP_SHORT = {
    "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm": "SOIC-20W",
    "Capacitor_SMD:C_0603_1608Metric": "0603",
    "Resistor_SMD:R_0603_1608Metric": "0603",
    "Capacitor_SMD:C_0805_2012Metric": "0805",
    "Capacitor_SMD:CP_Elec_6.3x5.4": "SMD,D6.3xL5.4mm",
    "Diode_SMD:D_SMA": "SMA(DO-214AC)",
    "Capacitor_SMD:C_1206_3216Metric": "1206",
    "Capacitor_SMD:CP_Elec_6.3x5.8": "SMD,D6.3xL6mm",
    "Diode_SMD:D_SOD-123": "SOD-123",
    "LED_SMD:LED_0603_1608Metric": "0603",
    "Package_TO_SOT_SMD:SOT-23-6": "SOT-23-6",
    "Package_TO_SOT_SMD:TSOT-23-6": "TSOT-23-6",
    "dmg1083:Texas_RPA0010A_VQFN-HR-10_3x3mm": "VQFN-HR-10(3x3)",
    "dmg1083:L_KOHER_MDA1365": "SMD,13.5x12.6mm",
    "Inductor_SMD:L_Sunlord_SWPA4030S": "SMD,4x4mm",
    "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12": "SMD (TYPE-C-31-M-12)",
    "RF_Module:ESP32-S3-WROOM-1": "SMD,25.5x18mm",
    "Package_TO_SOT_SMD:SOT-223-3_TabPin2": "SOT-223",
    "Capacitor_SMD:C_0805_2012Metric": "0805",
    "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A": "SMD-4P,5.1x5.1mm",
}

# BOM grouped by LCSC part
groups = {}
for ref, p in sorted(D.PARTS.items()):
    if p["lcsc"]:
        groups.setdefault((p["value"], p["fp"], p["lcsc"], p["mpn"]), []).append(ref)
with open(os.path.join(JLC, "bom_jlc.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN"])
    for (val, fp, lcsc, mpn), refs in sorted(groups.items(), key=lambda g: g[1][0]):
        w.writerow([val, ",".join(sorted(refs)), FP_SHORT.get(fp, fp), lcsc, mpn])

# CPL (mm, origin = board bottom-left, Y up, top side) -- same frame as the gerbers/drill (drill-file origin)
#  * position = centre of the footprint's copper-pad bounding box (JLC centres its parts on the pads; KiCad's
#    footprint origin is elsewhere for U1 (WROOM-1) and J4 (USB-C))
#  * rotation = KiCad rotation + JLC library offset for the package (JLC_ROT below)
import re  # noqa: E402
import pcbnew  # noqa: E402

JLC_ROT = [            # (footprint name regex, degrees added) -- standard KiCad -> JLC/EasyEDA package offsets
    (r"^SOIC-", 270),
    (r"^SOT-223", 180),
    (r"^SOT-23-", 180),
    (r"^TSOT-23-", 180),
    (r"VQFN|^QFN-", 270),
]
board = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", D.PROJECT + ".kicad_pcb"))
NM = 1e6
_ao = board.GetDesignSettings().GetAuxOrigin()          # = drill/place origin = board bottom-left
AOX, AOY = _ao.x / NM, _ao.y / NM
rows = []
for fp in board.GetFootprints():
    ref = fp.GetReference()
    if not D.PARTS.get(ref, {}).get("lcsc") or fp.IsDNP():
        continue
    pads = list(fp.Pads())
    bbs = [p.GetBoundingBox() for p in pads]
    cx = (min(bb.GetLeft() for bb in bbs) + max(bb.GetRight() for bb in bbs)) / 2 / NM
    cy = (min(bb.GetTop() for bb in bbs) + max(bb.GetBottom() for bb in bbs)) / 2 / NM
    x, y = cx - AOX, AOY - cy
    name = fp.GetFPID().GetLibItemName().wx_str()
    rot_k = fp.GetOrientationDegrees() % 360
    off = next((d for rx, d in JLC_ROT if re.search(rx, name)), 0)
    rows.append((ref, x, y, (rot_k + off) % 360, rot_k, off, name))
rows.sort(key=lambda r: (re.sub(r"\d", "", r[0]), int(re.sub(r"\D", "", r[0]) or 0)))
with open(os.path.join(JLC, "cpl_jlc.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for ref, x, y, rot, _, _, _ in rows:
        w.writerow([ref, "%.3fmm" % x, "%.3fmm" % y, "Top", "%g" % rot])
with open(os.path.join(JLC, "cpl_rotation_offsets.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Footprint", "KiCad rotation", "JLC offset", "CPL rotation"])
    for ref, x, y, rot, rk, off, name in rows:
        w.writerow([ref, name, "%g" % rk, "%g" % off, "%g" % rot])
rows = [{"Ref": r[0]} for r in rows]
missing = [r for r, p in D.PARTS.items() if p["lcsc"] and r not in {x["Ref"] for x in rows}]
if missing:
    raise SystemExit("CPL missing: %s" % missing)

with open(os.path.join(ROOT, "fab", "hand_solder_parts.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Ref", "Part", "Qty", "Notes"])
    w.writerow(["J1", "2x15 shrouded box header, 2.54 mm, straight", 1,
                "Key slot towards the board edge. Ribbon: straight-through IDC, pin 1 to pin 1."])
    w.writerow(["J2", "2-pin screw terminal 5.08 mm rated >=15 A (Phoenix MKDS 3/2-5,08, 24 A, or clone)", 1,
                "TILE 5V OUT on the bottom edge next to J1, wire entry facing the edge. Right screw (by J1) = +5 V, left = GND. Use >=1.5 mm2 (16 AWG) leads for 8-10 A."])
    w.writerow(["H1-H4", "M3 screws / standoffs", 4, "3.2 mm holes, 3.2 mm copper keep-out"])
print("BOM/CPL written:", len(groups), "BOM lines,", sum(len(v) for v in groups.values()), "placements")
