"""Independent check of the finished design against pcb-handoff.md section 3 and 7.

Reads (1) the netlist KiCad exports from the schematic and (2) the pad nets in the
routed .kicad_pcb, and checks every row of the brief's table, written out again
here by hand (not imported from design.py).  Run with KiCad's Python.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from sexpr import parse, find, findall  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kicad"))

# --- pcb-handoff.md section 3, transcribed ---------------------------------
BRIEF = [  # signal, gpio, J1 pin
    ("A", 17, 3), ("B", 18, 4), ("C", 5, 9), ("D", 6, 10), ("E", 10, 11),
    ("GCLK", 15, 5), ("LAT", 16, 6), ("DCLK", 7, 7),
    ("R1", 4, 12), ("G1", 21, 13), ("B1", 14, 14),
    ("R2", 47, 16), ("G2", 42, 17), ("B2", 41, 18),
    ("R3", 40, 19), ("G3", 39, 20), ("B3", 38, 21),
    ("R4", 37, 23), ("G4", 36, 24), ("B4", 35, 25),
]
BUFFER = {"U2": ["GCLK", "A", "B", "C", "D", "E", "LAT", "DCLK"],
          "U3": ["R1", "G1", "B1", "R2", "G2", "B2", "R3", "G3"],
          "U4": ["B3", "R4", "G4", "B4"]}
SERIES = {"GCLK", "DCLK", "LAT"}
J1_GND = [15, 22]
J1_UNCONNECTED = [1, 2, 8, 26, 27, 28, 29, 30]
MUST_BE_FREE = [1, 2, 48]  # brief 7.4 (GPIO19/20 are the native USB in v0.4, checked separately)
# Espressif ESP32-S3-DevKitC-1 v1.1 user guide, header tables (J1 left, J3 right)
DK_J1 = ["3V3", "3V3", "RST", 4, 5, 6, 7, 15, 16, 17, 18, 8, 3, 46, 9, 10, 11, 12, 13, 14, "5V", "GND"]
DK_J3 = ["GND", 43, 44, 1, 2, 42, 41, 40, 39, 38, 37, 36, 35, 0, 45, 48, 47, 21, 20, 19, "GND", "GND"]


# ESP32-S3-WROOM-1 datasheet pin order (independent transcription)
MOD = ["GND", "3V3", "EN", 4, 5, 6, 7, 15, 16, 17, 18, 8, 19, 20, 3, 46, 9, 10, 11, 12, 13, 14, 21, 47, 48, 45,
       0, 35, 36, 37, 38, 39, 40, 41, 42, 44, 43, 2, 1, "GND"]


def dk_pad(name):
    return str(MOD.index(name) + 1)


VALUES = {}


def sch_netlist():
    nl = parse(open(os.path.join(ROOT, "dmg1083_driver.net")).read())
    for comp in findall(find(nl, "components"), "comp"):
        VALUES[find(comp, "ref")[1]] = find(comp, "value")[1]
    pin2net, net2pins = {}, {}
    for net in findall(find(nl, "nets"), "net"):
        name = find(net, "name")[1]
        for node in findall(net, "node"):
            k = (find(node, "ref")[1], find(node, "pin")[1])
            pin2net[k] = name
            net2pins.setdefault(name, set()).add(k)
    return pin2net, net2pins


def pcb_netlist():
    import pcbnew
    b = pcbnew.LoadBoard(os.path.join(ROOT, "dmg1083_driver.kicad_pcb"))
    pin2net, net2pins = {}, {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetCode() > 0:
                k = (fp.GetReference(), p.GetNumber())
                pin2net[k] = p.GetNetname()
                net2pins.setdefault(p.GetNetname(), set()).add(k)
    return pin2net, net2pins


def check(label, pin2net, net2pins, out):
    errs = 0

    def ok(cond, msg):
        nonlocal errs
        out.append(("  PASS  " if cond else "  FAIL  ") + msg)
        if not cond:
            errs += 1

    def net(ref, pin):
        n = pin2net.get((ref, str(pin)))
        return None if (n is None or n.startswith("unconnected-")) else n

    def members(n):
        return {k for k in net2pins.get(n, set()) if not k[0].startswith("#")}

    out.append("== %s ==" % label)
    for sig, gpio, jpin in BRIEF:
        u = [k for k, v in BUFFER.items() if sig in v][0]
        n_in = net("U1", dk_pad(gpio))
        # which A pin of the assigned buffer is on the GPIO net?
        a_pins = [p for (r, p) in members(n_in) if r == u and 2 <= int(p) <= 9] if n_in else []
        if len(a_pins) != 1:
            ok(False, "%-4s GPIO%-2d: no single %s A-pin on its net (%s)" % (sig, gpio, u, n_in))
            continue
        k = int(a_pins[0]) - 1          # channel
        b_pin = 19 - k
        n_out = net(u, b_pin)
        ok(members(n_in) == {("U1", dk_pad(gpio)), (u, a_pins[0])},
           "%-4s GPIO%-2d (DevKit pad %s) -> %s.A%d (pin %s) only" % (sig, gpio, dk_pad(gpio), u, k, a_pins[0]))
        if sig in SERIES:
            rs = [(r, p) for (r, p) in members(n_out) if r.startswith("R")]
            ok(len(rs) == 1 and len(members(n_out)) == 2, "%-4s %s.B%d (pin %d) -> series R %s" % (sig, u, k, b_pin, rs))
            if rs:
                r = rs[0][0]
                other = "1" if rs[0][1] == "2" else "2"
                n_j = net(r, other)
                ok(members(n_j) == {(r, other), ("J1", str(jpin))},
                   "%-4s %s -> J1 pin %d only (net %s)" % (sig, r, jpin, n_j))
        else:
            ok(members(n_out) == {(u, str(b_pin)), ("J1", str(jpin))},
               "%-4s %s.B%d (pin %d) -> J1 pin %d only (net %s)" % (sig, u, k, b_pin, jpin, n_out))
    for p in J1_GND:
        ok(net("J1", p) == "GND", "J1 pin %d is GND" % p)
    for p in J1_UNCONNECTED:
        ok(net("J1", p) is None, "J1 pin %d unconnected" % p)
    for g in MUST_BE_FREE + [3, 45, 46, 43, 44]:
        ok(net("U1", dk_pad(g)) is None, "GPIO%d has no connection" % g)
    ok(net("U1", dk_pad(38)) is not None, "note: GPIO38 is B3 here (and the v1.1 DevKit RGB LED)")
    oe = net("U1", dk_pad(9))
    ok(all(net(u, 19) == oe for u in BUFFER) and ("R1", "1") in members(oe), "/OE of U2-U4 + 10k pull-up on GPIO9 (%s)" % oe)
    ok(net("R1", "2") == "+5V", "pull-up R1 to +5V")
    for u in BUFFER:
        ok(net(u, 1) == "+5V" and net(u, 20) == "+5V" and net(u, 10) == "GND", "%s DIR=VCC=+5V, GND" % u)
    for p in (6, 7, 8, 9):
        ok(net("U4", p) == "GND", "U4 unused A input pin %d tied to GND" % p)
    for p in (11, 12, 13, 14):
        ok(net("U4", p) is None, "U4 unused B output pin %d open" % p)
    # ---- v0.2 power section
    # ---- v0.4 module support
    ok(net("U1", dk_pad(19)) == net("J4", "A7") == net("J4", "B7") and net("U1", dk_pad(20)) == net("J4", "A6") == net("J4", "B6")
       and net("U1", dk_pad(19)) and net("U1", dk_pad(20)), "USB-C D-/D+ (both orientations) -> GPIO19/GPIO20 native USB")
    ok(net("U8", 3) == "+5V" and net("U8", 2) == net("U1", "2") == "+3V3" and net("U8", 1) == "GND", "AMS1117-3.3: logic 5 V -> module 3V3")
    ok(all(net("U1", p) == "GND" for p in ("1", "40", "41")), "module GND pins + EPAD")
    en = net("U1", "3")
    ok(en and net("R30", 2) == en and net("R30", 1) == "+3V3" and net("C43", 1) == en and net("C43", 2) == "GND"
       and VALUES.get("R30") == "10k" and VALUES.get("C43") == "1uF",
       "EN: 10k pull-up, 1uF to GND (power-on reset)")
    bt = net("U1", dk_pad(0))
    ok(bt and {net("SW2", 1), net("SW2", 2)} == {bt, "GND"}, "GPIO0: BOOT button to GND (internal pull-up)")
    ok(all(net(u, 20) == "+5V" for u in BUFFER) and net("L2", "2") == "+5V" and net("U7", "1") == "+5V",
       "245 VCC on the logic 5 V made by U7 (AP63205)")
    vb = net("J4", "A4")
    ok(vb and all(net("J4", p) == vb for p in ("A9", "B4", "B9")) and net("U5", 8) == vb and net("U7", 3) == vb,
       "USB-C VBUS -> U5 VIN and U7 VIN (%s)" % vb)
    ok(net("J4", "A5") == net("U6", 4) and net("J4", "B5") == net("U6", 5) and net("U6", 4) and net("U6", 5),
       "USB-C CC1/CC2 -> CH221K")
    ok(VALUES.get("R11") == "200k" and net("R11", 1) == net("U6", 6) and net("R11", 2) == "GND", "CH221K Rset 200k on CFG = 20 V")
    ok(net("R12", 1) == net("U6", 4) and net("R13", 1) == net("U6", 5) and VALUES.get("R12") == VALUES.get("R13") == "5.1k",
       "5.1k Rd on CC1/CC2 (WCH reference)")
    ok(net("D2", 1) == vb and net("D2", 2) == "GND" and VALUES.get("D2") == "SMAJ24A", "SMAJ24A TVS on VBUS")
    t5 = net("J2", 2)
    ok(t5 and net("L1", 2) == t5 and net("J2", 1) == "GND" and net("U5", 6) == net("L1", 1),
       "U5 SW -> L1 -> J2 pin 2 (tile +5 V, right screw); J2 pin 1 GND (%s)" % t5)
    ok(net("U1", dk_pad(8)) == net("R21", 2) == net("R22", 1) and net("R21", 1) == vb and net("R22", 2) == "GND"
       and VALUES.get("R21") == "100k" and VALUES.get("R22") == "10k", "GPIO8 = VBUS x 10k/(100k+10k)")
    ok(net("U1", dk_pad(12)) == net("U5", 4) == net("R19", 2) and net("R19", 1) == "+3V3", "GPIO12 = TILE_PG (3.3 V pull-up)")
    # converter set points from the actual resistor values
    def kohm(v):
        v = v.lower().replace("r", "")
        return float(v[:-1]) * 1e3 if v.endswith("k") else float(v)
    rt, rb = kohm(VALUES["R17"]), kohm(VALUES["R18"])
    vout = 0.6 * (1 + rt / rb)
    ok(5.0 <= vout <= 5.2 and net("R17", 1) == t5 and net("R17", 2) == net("U5", 2) == net("R18", 1),
       "TPS56A37 FB divider %s/%s -> Vout %.2f V" % (VALUES["R17"], VALUES["R18"], vout))
    r1, r2 = kohm(VALUES["R14"]), kohm(VALUES["R15"])
    von = (1.18 * (r1 + r2) - r1 * r2 * 1e-6) / r2
    voff = (1.07 * (r1 + r2) - r1 * r2 * 4e-6) / r2
    ok(12.5 < von < 14.9 and 11.0 < voff < 12.5 and net("R14", 1) == vb and net("R14", 2) == net("U5", 1) == net("R15", 1),
       "TPS56A37 EN UVLO %s/%s: on at %.1f V, off below %.1f V (15/20 V run, <=12 V off)" % (VALUES["R14"], VALUES["R15"], von, voff))
    ok(VALUES.get("R16") == "52.3k" and net("R16", 1) == net("U5", 10) and net("R16", 2) == "GND", "MODE 52.3k to GND")
    ok(net("C15", 1) == net("U5", 6) and net("C15", 2) == net("U5", 7), "BOOT cap between BOOT and SW")
    ok(net("U5", 9) == "GND" and net("U5", 3) == "GND", "PGND/AGND to GND")
    ok(net("U1", dk_pad(13)) is None, "GPIO13 unused")
    led = net("U1", dk_pad(11))
    ok(led and members(led) == {("U1", dk_pad(11)), ("R20", "1")} and net("R20", 2) == net("D4", 2) and net("D4", 1) == "GND"
       and VALUES.get("R20") == "1k", "status LED: GPIO11 -> 1k -> D4 anode, cathode GND")
    out.append("  -> %d failure(s)" % errs)
    return errs


def main():
    out = []
    e = check("schematic netlist (kicad-cli export)", *sch_netlist(), out)
    try:
        e += check("routed PCB pad nets", *pcb_netlist(), out)
    except ImportError:
        out.append("(pcbnew not available: PCB check skipped)")
    txt = "\n".join(out)
    print(txt)
    with open(os.path.join(ROOT, "..", "docs", "netlist_check.txt"), "w") as f:
        f.write(txt + "\n")
    sys.exit(1 if e else 0)


if __name__ == "__main__":
    main()
