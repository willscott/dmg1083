"""Generate kicad/dmg1083_driver.kicad_sch from design.py (labels on every pin)."""
import math
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402
from sexpr import parse, dump, find, findall, Sym, q  # noqa: E402

KI = os.path.expanduser("~/Applications/KiCad/KiCad.app/Contents/SharedSupport")
ROOT = os.path.join(os.path.dirname(__file__), "..", "kicad")
SHEET_UUID = "6a1f0c2e-3b51-4d8e-9a07-1083d0000001"

_libcache = {}


def load_lib(name):
    if name not in _libcache:
        if name == "dmg1083":
            p = os.path.join(ROOT, "dmg1083.kicad_sym")
        else:
            p = os.path.join(KI, "symbols", name + ".kicad_sym")
        _libcache[name] = parse(open(p).read())
    return _libcache[name]


def get_symbol(lib_id):
    lib, name = lib_id.split(":")
    L = load_lib(lib)
    syms = {s[1]: s for s in findall(L, "symbol")}
    s = syms[name]
    ext = find(s, "extends")
    if ext:
        parent = get_symbol(lib + ":" + ext[1])
        own_props = {p[1]: p for p in findall(s, "property")}
        out = [Sym("symbol"), lib_id]
        for x in parent[2:]:
            if isinstance(x, list) and x[0] == "property":
                out.append(own_props.pop(x[1], x))
            elif isinstance(x, list) and x[0] == "symbol":
                y = list(x)
                y[1] = name + y[1][len(ext[1]):]
                out.append(y)
            else:
                out.append(x)
        for p in own_props.values():
            out.append(p)
        return out
    out = list(s)
    out[1] = lib_id
    return out


def sym_pins(symdef):
    """[(number, name, x, y, angle, type)] in lib coords (unit 1 / common)."""
    pins = []
    for sub in findall(symdef, "symbol"):
        for p in findall(sub, "pin"):
            at = find(p, "at")
            num = find(p, "number")[1]
            nm = find(p, "name")[1]
            pins.append((num, nm, float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0, str(p[1])))
    return pins


def xform(lx, ly, X, Y, rot):
    x, y = lx, -ly
    r = math.radians(rot)
    c, s = round(math.cos(r)), round(math.sin(r))
    return (X + x * c + y * s, Y - x * s + y * c)


def rotv(vx, vy, rot):
    r = math.radians(rot)
    c, s = round(math.cos(r)), round(math.sin(r))
    return (vx * c + vy * s, -vx * s + vy * c)


def U():
    return str(uuid.uuid4())


items = []
lib_ids = set()
power_count = [0]


def place(lib_id, ref, value, X, Y, rot=0, fields=None, fp="", in_bom=True, dnp=False, hide_ref=False):
    lib_ids.add(lib_id)
    sd = get_symbol(lib_id)
    pins = sym_pins(sd)
    props = []
    props.append('(property "Reference" %s (at %.2f %.2f 0) (effects (font (size 1.27 1.27))%s))'
                 % (q(ref), X, Y - 2.54 if not hide_ref else Y, " (hide yes)" if hide_ref else ""))
    props.append('(property "Value" %s (at %.2f %.2f 0) (effects (font (size 1.27 1.27))))' % (q(value), X, Y + 2.54))
    props.append('(property "Footprint" %s (at %.2f %.2f 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(fp), X, Y))
    props.append('(property "Datasheet" "~" (at %.2f %.2f 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (X, Y))
    for k, v in (fields or {}).items():
        props.append('(property %s %s (at %.2f %.2f 0) (effects (font (size 1.27 1.27)) (hide yes)))' % (q(k), q(v), X, Y))
    pin_s = "\n".join('(pin %s (uuid "%s"))' % (q(p[0]), U()) for p in pins)
    items.append('''(symbol (lib_id %s) (at %.2f %.2f %d) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board yes) (dnp %s) (uuid "%s")
%s
%s
(instances (project "%s" (path "/%s" (reference %s) (unit 1)))))''' % (
        q(lib_id), X, Y, rot, "yes" if in_bom else "no", "yes" if dnp else "no", U(), "\n".join(props), pin_s,
        D.PROJECT, SHEET_UUID, q(ref), ))
    out = {}
    for num, nm, lx, ly, ang, typ in pins:
        px, py = xform(lx, ly, X, Y, rot)
        ox, oy = math.cos(math.radians(ang + 180)), -math.sin(math.radians(ang + 180))
        ox, oy = rotv(round(ox), round(oy), rot)
        out[num] = (round(px, 2), round(py, 2), ox, oy)
    return out


def wire(x1, y1, x2, y2):
    items.append('(wire (pts (xy %.2f %.2f) (xy %.2f %.2f)) (stroke (width 0) (type default)) (uuid "%s"))' % (x1, y1, x2, y2, U()))


def label(name, x, y, ox, oy):
    if ox > 0:
        ang, just = 0, "left"
    elif ox < 0:
        ang, just = 180, "right"
    elif oy < 0:
        ang, just = 90, "left"
    else:
        ang, just = 270, "right"
    items.append('(label %s (at %.2f %.2f %d) (effects (font (size 1.27 1.27)) (justify %s bottom)) (uuid "%s"))'
                 % (q(name), x, y, ang, just, U()))


POWER = {"+5V": "power:+5V", "GND": "power:GND", "+3V3": "power:+3V3"}


def power(net, x, y, rot=0):
    power_count[0] += 1
    ref = "#PWR%03d" % power_count[0]
    place(POWER[net], ref, net, x, y, rot, hide_ref=True)


def pwr_flag(x, y):
    power_count[0] += 1
    place("power:PWR_FLAG", "#FLG%03d" % power_count[0], "PWR_FLAG", x, y, 0, hide_ref=True)


def noconn(x, y):
    items.append('(no_connect (at %.2f %.2f) (uuid "%s"))' % (x, y, U()))


def text(s, x, y, size=1.27):
    items.append('(text %s (exclude_from_sim no) (at %.2f %.2f 0) (effects (font (size %.2f %.2f)) (justify left top)) (uuid "%s"))'
                 % (q(s), x, y, size, size, U()))


def hookup(ref, pins, stub=2.54):
    """Attach a net label / power symbol / NC flag to every pin of ref."""
    for num, (px, py, ox, oy) in pins.items():
        net = D.CONN[ref].get(num)
        if (ref, num) in D.NC:
            noconn(px, py)
            continue
        if net is None:
            raise SystemExit("unassigned pin %s.%s" % (ref, num))
        ex, ey = px + ox * stub, py + oy * stub
        wire(px, py, ex, ey)
        if net in POWER:
            if net == "GND":
                rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[(int(ox), int(oy))]
            else:
                rot = {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[(int(ox), int(oy))]
            power(net, ex, ey, rot)
        else:
            label(net, ex, ey, ox, oy)


def fields(ref):
    p = D.PARTS[ref]
    f = {"MPN": p["mpn"]}
    if p["lcsc"]:
        f["LCSC"] = p["lcsc"]
    f["Assembly"] = "JLC SMT" if p["lcsc"] else "hand-solder"
    return f


def put(ref, X, Y, rot=0):
    p = D.PARTS[ref]
    pins = place(p["lib"], ref, p["value"], X, Y, rot, fields(ref), p["fp"])
    hookup(ref, pins)


def label_flag(net, x, y):
    """PWR_FLAG on a label-named net."""
    wire(x, y, x, y + 2.54)
    label(net, x, y + 2.54, 0, 1)
    pwr_flag(x, y)


def main():
    # ---- logic section (as v0.1)
    put("U1", 63.5, 101.6)
    put("U2", 152.4, 63.5)
    put("U3", 152.4, 127.0)
    put("U4", 152.4, 190.5)
    put("J1", 266.7, 101.6)
    put("R2", 210.82, 50.8, 90)
    put("R3", 210.82, 60.96, 90)
    put("R4", 210.82, 71.12, 90)
    put("C1", 190.5, 88.9)
    put("C2", 190.5, 152.4)
    put("C3", 190.5, 215.9)
    put("R1", 210.82, 101.6)
    put("U8", 99.06, 160.02)
    put("C40", 81.28, 165.1)
    put("C41", 116.84, 165.1)
    put("C42", 127.0, 165.1)
    put("R30", 30.48, 152.4)
    put("C43", 30.48, 172.72)
    put("SW2", 116.84, 193.04, 90)
    # ---- power section (row at y >= 250)
    put("J4", 45.72, 290.83)
    put("D2", 91.44, 279.4, 90)
    put("U6", 96.52, 317.5)
    put("R10", 76.2, 309.88)
    put("C10", 76.2, 330.2)
    put("R11", 81.28, 342.9)
    put("R12", 119.38, 330.2)
    put("R13", 129.54, 330.2)
    put("U5", 182.88, 287.02)
    put("C12", 139.7, 279.4)
    put("C13", 149.86, 279.4)
    put("C14", 160.02, 279.4)
    put("R14", 152.4, 302.26)
    put("R15", 152.4, 317.5)
    put("R16", 162.56, 317.5)
    put("C16", 172.72, 317.5)
    put("C15", 215.9, 264.16)
    put("L1", 236.22, 279.4, 90)
    put("R17", 220.98, 307.34)
    put("C17", 231.14, 307.34)
    put("R18", 220.98, 325.12)
    put("R19", 210.82, 340.36)
    for i, cc in enumerate(("C20", "C21", "C22", "C23")):
        put(cc, 259.08 + 10.16 * i, 294.64)
    put("J2", 335.28, 287.02)
    put("R20", 325.12, 312.42)
    put("D4", 325.12, 325.12, 90)
    put("U7", 101.6, 375.92)
    put("C30", 81.28, 378.46)
    put("C31", 124.46, 365.76, 90)
    put("L2", 144.78, 375.92, 90)
    put("C32", 162.56, 381.0)
    put("C33", 172.72, 381.0)
    put("R21", 200.66, 368.3)
    put("R22", 200.66, 386.08)
    put("C34", 210.82, 386.08)
    for i in range(4):
        p = D.PARTS["H%d" % (i + 1)]
        place(p["lib"], "H%d" % (i + 1), p["value"], 381.0 + i * 12.7, 220.98, 0, fields("H%d" % (i + 1)), p["fp"], in_bom=False)
    # power flags
    for net, x in (("+5V", 381.0), ("GND", 393.7)):
        y = 241.3
        wire(x, y, x, y + 2.54)
        power(net, x, y if net == "+5V" else y + 2.54, 0)
        pwr_flag(x, y + 2.54 if net == "+5V" else y)
    label_flag("VBUS", 406.4, 241.3)
    # notes
    text("%s %s  (%s)" % (D.TITLE, D.REV, D.DATE), 20.32, 22.86, 2.5)
    notes = [
        "v0.6: ESP32-S3-WROOM-1-N8R2 on board; USB-C = PD power + native USB data (GPIO19 D-, GPIO20 D+). CH221K asks the charger for 20 V (Rset 200k). TPS56A37 makes 5.1 V / 8 A for the tile (J2).",
        "  Tile converter enable: EN divider 226k/20.5k -> on at VBUS >= 14.0 V, off below 12.0 V (15 V runs degraded; 5/9/12 V keep the tile off).",
        "  AP63205 makes the 5 V logic rail from any VBUS (5-20 V; ~100% duty at 5 V), so the ESP32 always runs and can report.",
        "  VBUS_SENSE = VBUS/11 on GPIO8 (ADC1_CH7). TILE_PG (TPS56A37 power-good, 3.3 V pull-up) on GPIO12.",
        "  AMS1117-3.3 makes 3V3 for the module from the logic 5 V. EN: 10k/1uF power-on reset (no RESET button); GPIO0: BOOT button.",
        "Firmware: mrcodetastic/ESP32S3-MBI5153-DMG1075-DMA, env esp32-s3-devkitc-1-n8r2-livegrid, GPIO_MAPPING_PCB_LIVEGRID.",
        "  Add: GPIO9 LOW after matrix.start() only when TILE_PG is high; cap brightness when VBUS_SENSE < ~18 V (15 V charger).",
        "All tile signals pass through 74HCT245 (A=3.3V side from ESP32, B=5V side to tile). DIR tied high (A->B).",
        "BUF_OE (/OE of U2-U4) = ESP32 GPIO9 with 10k pull-up to the logic 5 V: outputs stay Hi-Z through boot.",
        "33R series resistors on GCLK (tile OE), LAT, DCLK (tile CLK). U4 channels 5-8 unused: A inputs to GND, B outputs open.",
        "Module: ESP32-S3-WROOM-1-N8R2 (or N8). NEVER R8: octal PSRAM uses GPIO33-37.",
        "Left untouched: GPIO1, GPIO2 (firmware), GPIO48, GPIO3/45/46 (strapping), GPIO43/44 (UART0). GPIO19/20 = USB.",
        "Laptop on the USB-C (5 V): logic + module run and can be flashed; the tile converter stays off (needs >= 14 V).",
        "Status LED D4 on GPIO11 (active high via 1k): firmware can PWM-dim, blink or switch it off.",
    ]
    for i, n in enumerate(notes):
        text(n, 330.2, 25.4 + i * 3.81, 1.27)

    lib_sec = "\n".join(dump(get_symbol(l), 1) for l in sorted(lib_ids))
    out = '''(kicad_sch
	(version 20250114)
	(generator "eeschema")
	(generator_version "9.0")
	(uuid "%s")
	(paper "A2")
	(title_block (title %s) (date %s) (rev %s) (company "will") (comment 1 "Generated from tools/design.py") (comment 2 "Tile: digiLED DMG1083/DMG1075, 2x15 data header"))
	(lib_symbols
%s
	)
%s
	(sheet_instances (path "/" (page "1")))
	(embedded_fonts no)
)
''' % (SHEET_UUID, q(D.TITLE), q(D.DATE), q(D.REV), lib_sec, "\n".join(items))
    with open(os.path.join(ROOT, D.PROJECT + ".kicad_sch"), "w") as f:
        f.write(out)
    print("schematic written,", len(items), "items")


if __name__ == "__main__":
    main()
