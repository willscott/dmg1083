"""Generate the project-local symbol + footprint for the ESP32-S3-DevKitC-1 socket."""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "kicad")


def pin_name(n):
    return n if isinstance(n, str) else "GPIO%d" % n


def pin_type(n, idx=None):
    if n == "3V3":
        return "power_out" if idx == 0 else "passive"
    if n in ("5V", "GND"):
        return "passive"
    if n == "RST":
        return "input"
    return "bidirectional"


def symbol():
    pins = []
    for i, n in enumerate(D.DEVKIT_J1):
        y = 26.67 - i * 2.54
        pins.append('\t\t\t(pin %s line (at -17.78 %.2f 0) (length 2.54) (name "%s" (effects (font (size 1.27 1.27)))) (number "%d" (effects (font (size 1.27 1.27)))))'
                    % (pin_type(n, i), y, pin_name(n), i + 1))
    for i, n in enumerate(D.DEVKIT_J3):
        y = 26.67 - i * 2.54
        pins.append('\t\t\t(pin %s line (at 17.78 %.2f 180) (length 2.54) (name "%s" (effects (font (size 1.27 1.27)))) (number "%d" (effects (font (size 1.27 1.27)))))'
                    % (pin_type(n), y, pin_name(n), 22 + i + 1))
    s = '''(kicad_symbol_lib
	(version 20241209)
	(generator "dmg1083_gen")
	(symbol "ESP32-S3-DevKitC-1"
		(pin_names (offset 1.016))
		(exclude_from_sim no)
		(in_bom yes)
		(on_board yes)
		(property "Reference" "U" (at 0 31.75 0) (effects (font (size 1.27 1.27))))
		(property "Value" "ESP32-S3-DevKitC-1" (at 0 -31.75 0) (effects (font (size 1.27 1.27))))
		(property "Footprint" "dmg1083:ESP32-S3-DevKitC-1_Sockets" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(property "Datasheet" "https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(property "Description" "ESP32-S3-DevKitC-1 v1.1 on 2x 1x22 female sockets. Left = header J1, right = header J3 (Espressif numbering)." (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(symbol "ESP32-S3-DevKitC-1_0_1"
			(rectangle (start -15.24 29.21) (end 15.24 -29.21) (stroke (width 0.254) (type default)) (fill (type background)))
			(text "Header J1" (at -8.89 -27.94 0) (effects (font (size 1.27 1.27))))
			(text "Header J3" (at 8.89 -27.94 0) (effects (font (size 1.27 1.27))))
		)
		(symbol "ESP32-S3-DevKitC-1_1_1"
%s
		)
		(embedded_fonts no)
	)
%s
)
''' % ("\n".join(pins), extra_symbols())
    with open(os.path.join(ROOT, "dmg1083.kicad_sym"), "w") as f:
        f.write(s)


def _sym(name, ref, value, fp, desc, body, pins):
    """pins: list of (number, name, type, x, y, angle)."""
    ps = "\n".join('\t\t\t(pin %s line (at %.2f %.2f %d) (length 2.54) (name "%s" (effects (font (size 1.27 1.27)))) (number "%s" (effects (font (size 1.27 1.27)))))'
                   % (t, x, y, a, n, num) for num, n, t, x, y, a in pins)
    x1, y1, x2, y2 = body
    return '''	(symbol "%s"
		(pin_names (offset 1.016))
		(exclude_from_sim no) (in_bom yes) (on_board yes)
		(property "Reference" "%s" (at 0 %.2f 0) (effects (font (size 1.27 1.27))))
		(property "Value" "%s" (at 0 %.2f 0) (effects (font (size 1.27 1.27))))
		(property "Footprint" "%s" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(property "Description" "%s" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(symbol "%s_0_1"
			(rectangle (start %.2f %.2f) (end %.2f %.2f) (stroke (width 0.254) (type default)) (fill (type background)))
		)
		(symbol "%s_1_1"
%s
		)
		(embedded_fonts no)
	)''' % (name, ref, y1 + 1.27, value, y2 - 1.27, fp, desc, name, x1, y1, x2, y2, name, ps)


def extra_symbols():
    tps = _sym("TPS56A37", "U", "TPS56A37RPAR", "dmg1083:Texas_RPA0010A_VQFN-HR-10_3x3mm",
               "TI TPS56A37 4.5-28 V in, 10 A synchronous buck, VQFN-HR-10 (RPA)",
               (-10.16, 10.16, 10.16, -10.16),
               [("8", "VIN", "power_in", -12.7, 7.62, 0), ("1", "EN", "input", -12.7, 2.54, 0),
                ("10", "MODE", "input", -12.7, -2.54, 0), ("5", "SS", "passive", -12.7, -7.62, 0),
                ("7", "BOOT", "passive", 12.7, 7.62, 180), ("6", "SW", "power_out", 12.7, 2.54, 180),
                ("2", "FB", "input", 12.7, -2.54, 180), ("4", "PG", "open_collector", 12.7, -7.62, 180),
                ("9", "PGND", "power_in", -2.54, -12.7, 90), ("3", "AGND", "power_in", 2.54, -12.7, 90)])
    ch = _sym("CH221K", "U", "CH221K", "Package_TO_SOT_SMD:SOT-23-6",
              "WCH CH221K USB PD sink (5/9/12/15/20 V by Rset on CFG), SOT-23-6",
              (-7.62, 7.62, 7.62, -7.62),
              [("1", "VDD", "passive", -10.16, 5.08, 0), ("6", "CFG", "passive", -10.16, -2.54, 0),
               ("4", "CC1", "bidirectional", 10.16, 5.08, 180), ("5", "CC2", "bidirectional", 10.16, 2.54, 180),
               ("3", "PG", "open_collector", 10.16, -2.54, 180), ("2", "GND", "power_in", 0, -10.16, 90)])
    return tps + "\n" + ch


def _fp(name, descr, pads, fab, crt, silk=(), attr="smd"):
    out = []
    for num, x, y, w, h, shape in pads:
        out.append('\t(pad "%s" smd %s (at %.4f %.4f) (size %.4f %.4f) (layers "F.Cu" "F.Paste" "F.Mask")%s (uuid "%s"))'
                   % (num, shape, x, y, w, h, " (roundrect_rratio 0.2)" if shape == "roundrect" else "", uuid.uuid4()))
    g = []
    for layer, (x1, y1, x2, y2), w in [("F.Fab", fab, 0.1), ("F.CrtYd", crt, 0.05)]:
        for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
            g.append('\t(fp_line (start %.3f %.3f) (end %.3f %.3f) (stroke (width %.2f) (type solid)) (layer "%s") (uuid "%s"))'
                     % (a[0], a[1], b[0], b[1], w, layer, uuid.uuid4()))
    for (x1, y1, x2, y2) in silk:
        g.append('\t(fp_line (start %.3f %.3f) (end %.3f %.3f) (stroke (width 0.12) (type solid)) (layer "F.SilkS") (uuid "%s"))'
                 % (x1, y1, x2, y2, uuid.uuid4()))
    s = '''(footprint "%s"
	(version 20241229)
	(generator "dmg1083_gen")
	(layer "F.Cu")
	(descr "%s")
	(property "Reference" "REF**" (at 0 %.2f 0) (layer "F.SilkS") (uuid "%s") (effects (font (size 0.8 0.8) (thickness 0.12))))
	(property "Value" "%s" (at 0 %.2f 0) (layer "F.Fab") (uuid "%s") (effects (font (size 0.8 0.8) (thickness 0.12))))
	(attr %s)
%s
%s
)
''' % (name, descr, crt[1] - 0.8, uuid.uuid4(), name, crt[3] + 0.8, uuid.uuid4(), attr, "\n".join(g), "\n".join(out))
    with open(os.path.join(ROOT, "dmg1083.pretty", name + ".kicad_mod"), "w") as f:
        f.write(s)


def power_footprints():
    # TI RPA0010A land pattern (TPS56A37 datasheet SLVSHC9, "Example board layout"), top view, y down.
    P = [("1", -1.40, -0.75, 0.6, 0.25, "rect"), ("2", -1.40, -0.25, 0.6, 0.25, "rect"),
         ("3", -1.40, 0.25, 0.6, 0.25, "rect"), ("4", -1.40, 0.75, 0.6, 0.25, "rect"),
         ("10", -0.93, -1.40, 0.25, 0.6, "rect"), ("5", -0.93, 1.40, 0.25, 0.6, "rect"),
         ("7", 0.87, 1.40, 0.25, 0.6, "rect"), ("6", 0.37, 0.85, 0.25, 1.70, "rect"),
         ("9", -0.205, -0.65, 0.40, 2.10, "rect"), ("8", 0.945, -0.65, 0.40, 2.10, "rect"),
         ("8", 1.4225, -0.75, 0.555, 0.25, "rect"), ("8", 1.4225, -0.25, 0.555, 0.25, "rect"),
         ("8", 1.4225, 0.25, 0.555, 0.25, "rect")]
    _fp("Texas_RPA0010A_VQFN-HR-10_3x3mm",
        "TI RPA0010A VQFN-HR-10 3x3 mm HotRod (TPS56A37/TPS56837/TPS56637), land pattern per TI SLVSHC9",
        P, (-1.5, -1.5, 1.5, 1.5), (-1.8, -1.8, 1.8, 1.8),
        silk=[(-1.6, -1.95, -1.95, -1.95), (-1.95, -1.95, -1.95, -1.6)])
    # KOHER MDA1365 (13.5 x 12.6 mm), datasheet land pattern: 14.5 overall, 8.0 gap, 5.0 tall
    _fp("L_KOHER_MDA1365", "KOHER MDA1365 molded power inductor 13.5x12.6 mm",
        [("1", -5.625, 0, 3.25, 5.0, "roundrect"), ("2", 5.625, 0, 3.25, 5.0, "roundrect")],
        (-6.75, -6.3, 6.75, 6.3), (-7.6, -6.6, 7.6, 6.6),
        silk=[(-6.86, -2.8, -6.86, -6.41), (-6.86, -6.41, 6.86, -6.41), (6.86, -6.41, 6.86, -2.8),
              (-6.86, 2.8, -6.86, 6.41), (-6.86, 6.41, 6.86, 6.41), (6.86, 6.41, 6.86, 2.8)])


def footprint():
    """Natural orientation: antenna end up, J1 column at x=0 (pins downward), J3
    column at x=+22.86, USB connectors at the bottom.  Placed rotated 90 deg on the
    PCB so USB faces the right board edge."""
    P = 2.54
    ROW = 22.86
    out = []
    for i in range(22):
        out.append('\t(pad "%d" thru_hole %s (at 0 %.2f) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask") (uuid "%s"))'
                   % (i + 1, "rect" if i == 0 else "circle", i * P, uuid.uuid4()))
    for i in range(22):
        out.append('\t(pad "%d" thru_hole %s (at %.2f %.2f) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask") (uuid "%s"))'
                   % (22 + i + 1, "rect" if i == 0 else "circle", ROW, i * P, uuid.uuid4()))
    # DevKit body (Espressif DXF v1.1: 25.40 x 62.865, pin 22 is 8.00 from USB end;
    # module antenna overhangs the antenna end by ~6.9 mm)
    top = 21 * P + 8.0 - 62.865  # antenna-end PCB edge (y)
    bot = 21 * P + 8.0
    l, r = -1.27, ROW + 1.27
    g = []

    def line(x1, y1, x2, y2, layer, w=0.1, dash=False):
        g.append('\t(fp_line (start %.3f %.3f) (end %.3f %.3f) (stroke (width %.2f) (type %s)) (layer "%s") (uuid "%s"))'
                 % (x1, y1, x2, y2, w, "dash" if dash else "solid", layer, uuid.uuid4()))

    def rect(x1, y1, x2, y2, layer, w=0.1, dash=False):
        line(x1, y1, x2, y1, layer, w, dash)
        line(x2, y1, x2, y2, layer, w, dash)
        line(x2, y2, x1, y2, layer, w, dash)
        line(x1, y2, x1, y1, layer, w, dash)

    rect(l, top, r, bot, "F.Fab")
    rect(l + 3.7, top - 6.9, r - 3.7, top, "F.Fab", dash=True)  # antenna overhang
    rect(1.0, bot - 7.0, 9.0, bot + 0.5, "F.Fab")  # USB-C (UART)
    rect(ROW - 9.0, bot - 7.0, ROW - 1.0, bot + 0.5, "F.Fab")  # USB-C (USB)
    # sockets on silk + courtyard
    for x in (0, ROW):
        rect(x - 1.33, -1.33, x + 1.33, 21 * P + 1.33, "F.SilkS", 0.12)
        rect(x - 1.8, -1.8, x + 1.8, 21 * P + 1.8, "F.CrtYd", 0.05)
    # pin-1 marks
    line(-1.6, -1.6, -1.6, 0.0, "F.SilkS", 0.12)
    line(-1.6, -1.6, 0.0, -1.6, "F.SilkS", 0.12)
    line(ROW - 1.6, -1.6, ROW - 1.6, 0.0, "F.SilkS", 0.12)
    line(ROW - 1.6, -1.6, ROW, -1.6, "F.SilkS", 0.12)

    txt = []

    def text(s, x, y, layer, rot=0, size=1.0):
        txt.append('\t(fp_text user "%s" (at %.3f %.3f %d) (layer "%s") (uuid "%s") (effects (font (size %.2f %.2f) (thickness %.3f))))'
                   % (s, x, y, rot, layer, uuid.uuid4(), size, size, size * 0.15))

    text("ESP32-S3-DevKitC-1 (body)", ROW / 2, (top + bot) / 2, "F.Fab", 90)
    text("${REFERENCE}", ROW / 2, 10, "F.Fab", 90)

    s = '''(footprint "ESP32-S3-DevKitC-1_Sockets"
	(version 20241229)
	(generator "dmg1083_gen")
	(layer "F.Cu")
	(descr "Two 1x22 2.54mm female sockets for Espressif ESP32-S3-DevKitC-1 v1.1; rows 22.86mm apart (board 25.40mm wide, pins 1.27mm from each edge). Pads 1-22 = DevKit header J1, 23-44 = DevKit header J3.")
	(tags "ESP32-S3 DevKitC socket")
	(property "Reference" "REF**" (at %.2f %.2f 90) (layer "F.SilkS") (hide yes) (uuid "%s") (effects (font (size 1 1) (thickness 0.15))))
	(property "Value" "ESP32-S3-DevKitC-1" (at %.2f %.2f 90) (layer "F.Fab") (uuid "%s") (effects (font (size 1 1) (thickness 0.15))))
	(attr through_hole exclude_from_pos_files)
%s
%s
%s
)
''' % (ROW / 2, 30, uuid.uuid4(), ROW / 2, 40, uuid.uuid4(), "\n".join(g), "\n".join(txt), "\n".join(out))
    d = os.path.join(ROOT, "dmg1083.pretty")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "ESP32-S3-DevKitC-1_Sockets.kicad_mod"), "w") as f:
        f.write(s)


def tables():
    with open(os.path.join(ROOT, "sym-lib-table"), "w") as f:
        f.write('(sym_lib_table\n  (version 7)\n  (lib (name "dmg1083")(type "KiCad")(uri "${KIPRJMOD}/dmg1083.kicad_sym")(options "")(descr "DMG1083 project symbols"))\n)\n')
    with open(os.path.join(ROOT, "fp-lib-table"), "w") as f:
        f.write('(fp_lib_table\n  (version 7)\n  (lib (name "dmg1083")(type "KiCad")(uri "${KIPRJMOD}/dmg1083.pretty")(options "")(descr "DMG1083 project footprints"))\n)\n')


if __name__ == "__main__":
    os.makedirs(ROOT, exist_ok=True)
    symbol()
    footprint()
    power_footprints()
    tables()
    print("lib ok")
