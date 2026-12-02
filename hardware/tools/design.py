"""Single source of truth for the DMG1083 ESP32-S3 driver board, v0.6.

v0.6 vs v0.5: status LED D4 on GPIO11 (firmware PWM/blink/off) instead of the tile 5 V rail;
board narrowed from 101.6 mm to 97.0 mm.

v0.5 vs v0.4: tile-output bank 4x 47 uF (was 8x 22 uF); RESET button dropped (EN RC only), BOOT kept with
a 3D model; silkscreen cleaned up (plain labels, refs beside parts, no notes).

v0.4 vs v0.3: ESP32-S3-WROOM-1-N8R2 module soldered by JLC instead of the DevKit on sockets
(same GPIO map); the USB-C port carries power (PD) AND data (native USB on GPIO19/20);
AMS1117-3.3 for the module, EN RC + RESET/BOOT buttons; JLC Basic parts wherever reasonable.

v0.3 vs v0.2: tile terminal J2 on the bottom edge next to J1; logic buck (U7/L2) moved away from the
WROOM antenna to the top strip; J3 aux header dropped; no back silkscreen.

v0.2 = v0.1 logic section (unchanged netlist) + USB-C PD power:
  USB-C (PD sink CH221K asks for 20 V) -> TPS56A37 10 A buck -> 5.1 V tile output (J2)
                                        -> AP63205 2 A buck  -> 5 V logic (ESP32 + 245s)
Coordinates: mm, board origin top-left, y down.
"""

PROJECT = "dmg1083_driver"
TITLE = "DMG1083 ESP32-S3 driver"
REV = "v0.12"
DATE = "2026-11-09"

# ---------------------------------------------------------------- logic netlist (as v0.1)
SIGNALS = [
    ("GCLK", 15, 5, "U2"), ("A", 17, 3, "U2"), ("B", 18, 4, "U2"), ("C", 5, 9, "U2"),
    ("D", 6, 10, "U2"), ("E", 10, 11, "U2"), ("LAT", 16, 6, "U2"), ("DCLK", 7, 7, "U2"),
    ("R1", 4, 12, "U3"), ("G1", 21, 13, "U3"), ("B1", 14, 14, "U3"), ("R2", 47, 16, "U3"),
    ("G2", 42, 17, "U3"), ("B2", 41, 18, "U3"), ("R3", 40, 19, "U3"), ("G3", 39, 20, "U3"),
    ("B3", 38, 21, "U4"), ("R4", 37, 23, "U4"), ("G4", 36, 24, "U4"), ("B4", 35, 25, "U4"),
]
SERIES_R = {"GCLK": "R2", "LAT": "R3", "DCLK": "R4"}
OE_GPIO = 9
VBUS_SENSE_GPIO = 8   # ADC1_CH7
TILE_PG_GPIO = 12
J3_GPIOS = []
J1_GND = [15, 22]
J1_NC = {1: "CS", 2: "SLK", 8: "NC", 26: "NC", 27: "SR", 28: "NC", 29: "MSI", 30: "MSO"}

DEVKIT_J1 = ["3V3", "3V3", "RST", 4, 5, 6, 7, 15, 16, 17, 18, 8, 3, 46, 9, 10, 11, 12, 13, 14, "5V", "GND"]
DEVKIT_J3 = ["GND", 43, 44, 1, 2, 42, 41, 40, 39, 38, 37, 36, 35, 0, 45, 48, 47, 21, 20, 19, "GND", "GND"]


# ESP32-S3-WROOM-1 pin numbers (KiCad RF_Module:ESP32-S3-WROOM-1 / Espressif datasheet)
MODULE_PINS = {"GND": ["1", "40", "41"], "3V3": ["2"], "EN": ["3"],
               4: "4", 5: "5", 6: "6", 7: "7", 15: "8", 16: "9", 17: "10", 18: "11", 8: "12",
               19: "13", 20: "14", 3: "15", 46: "16", 9: "17", 10: "18", 11: "19", 12: "20", 13: "21",
               14: "22", 21: "23", 47: "24", 48: "25", 45: "26", 0: "27", 35: "28", 36: "29", 37: "30",
               38: "31", 39: "32", 40: "33", 41: "34", 42: "35", 44: "36", 43: "37", 2: "38", 1: "39"}


def devkit_pad(name):
    """Module pad number(s) for a GPIO number or 'GND'/'3V3'/'EN' (name kept for older tools)."""
    v = MODULE_PINS[name]
    return list(v) if isinstance(v, list) else [v]


# ---------------------------------------------------------------- placement
G = 0.635
DX = 25.4                      # logic section shifted right vs v0.1
BOARD_W = 97.0
BOARD_H = 63.5
DEVKIT_ORIGIN = (16.51 + DX, 31.75)   # v0.3 DevKit position (used only for silk placement)
MODULE_XY = (66.0, 13.25)             # WROOM-1 centre, antenna up, flush with the top edge (y = 0.5)
U_X = {"U2": 26.67 + DX, "U3": 43.18 + DX, "U4": 59.69 + DX}
U_Y = 42.545
J1_ORIGIN = (22.86 + DX, 58.42)
HOLES = [(3.175, 3.81), (93.825, 3.81), (3.175, 59.69), (93.825, 59.69)]

# power section anchors
USB_Y = 12.7                   # USB-C centre line (opening faces left board edge)
U5_XY = (26.0, 20.32)          # TPS56A37 (VIN pad right, SW down, PGND up, signals left)
L1_XY = (26.0, 31.25)          # 3.3 uH, pads at y = 25.625 (SW) / 36.875 (+5V_TILE)


def tile_pin_xy(pin):
    k = (pin + 1) // 2
    return J1_ORIGIN[0] + (k - 1) * 2.54, J1_ORIGIN[1] - (0 if pin % 2 else 2.54)


def channel_map():
    out = {}
    for u in ("U2", "U3", "U4"):
        sigs = [s for s in SIGNALS if s[3] == u]
        sigs.sort(key=lambda s: (tile_pin_xy(s[2])[0], -tile_pin_xy(s[2])[1]))
        k = 8 if len(sigs) == 8 else len(sigs)
        for s in sigs:
            out[s[0]] = (u, k)
            k -= 1
    return out


CHANNELS = channel_map()

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"


def R(val, lcsc, mpn, pos):
    return dict(lib="Device:R", value=val, fp=R0603, lcsc=lcsc, mpn=mpn, pos=pos)


def C(val, lcsc, mpn, pos, fp=C0603):
    return dict(lib="Device:C", value=val, fp=fp, lcsc=lcsc, mpn=mpn, pos=pos)


ux, uy = U5_XY
PARTS = {
    # ---------------- logic section (v0.1, shifted by DX)
    "U1": dict(lib="RF_Module:ESP32-S3-WROOM-1", value="ESP32-S3-WROOM-1-N8R2", fp="RF_Module:ESP32-S3-WROOM-1",
               lcsc="C2913204", mpn="Espressif ESP32-S3-WROOM-1-N8R2 (8 MB flash, 2 MB quad PSRAM)",
               pos=(MODULE_XY[0], MODULE_XY[1], 0)),
    "U8": dict(lib="Regulator_Linear:AMS1117-3.3", value="AMS1117-3.3", fp="Package_TO_SOT_SMD:SOT-223-3_TabPin2",
               lcsc="C6186", mpn="AMS1117-3.3", pos=(68.0, 11.5, 0)),
    "C40": dict(lib="Device:C", value="22uF 25V", fp="Capacitor_SMD:C_0805_2012Metric", lcsc="C45783",
                mpn="Samsung CL21A226MAQNNNE", pos=(63.5, 11.5, 90)),
    "C41": dict(lib="Device:C", value="22uF 25V", fp="Capacitor_SMD:C_0805_2012Metric", lcsc="C45783",
                mpn="Samsung CL21A226MAQNNNE", pos=(73.4, 8.6, 90)),
    "C42": dict(lib="Device:C", value="100nF", fp="Capacitor_SMD:C_0603_1608Metric", lcsc="C14663",
                mpn="Yageo CC0603KRX7R9BB104", pos=(73.4, 11.6, 90)),
    "R30": dict(lib="Device:R", value="10k", fp="Resistor_SMD:R_0603_1608Metric", lcsc="C25804",
                mpn="UNI-ROYAL 0603WAF1002T5E", pos=(73.4, 14.4, 90)),
    "C43": dict(lib="Device:C", value="1uF", fp="Capacitor_SMD:C_0603_1608Metric", lcsc="C15849",
                mpn="Samsung CL10A105KB8NNNC", pos=(73.4, 17.4, 90)),
    "SW1": dict(lib="Switch:SW_Push", value="RESET", fp="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", lcsc="C318884",
                mpn="TS-1187A-B-A-B 5.1x5.1 tactile", pos=(68.0, 20.5, 0)),
    "SW2": dict(lib="Switch:SW_Push", value="BOOT", fp="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", lcsc="C318884",
                mpn="TS-1187A-B-A-B 5.1x5.1 tactile", pos=(90.0, 31.0, 0)),
    "U2": dict(lib="74xx:74HC245", value="74HCT245D", fp="Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm",
               lcsc="C5979", mpn="Nexperia 74HCT245D,653", pos=(U_X["U2"], U_Y, -90)),
    "U3": dict(lib="74xx:74HC245", value="74HCT245D", fp="Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm",
               lcsc="C5979", mpn="Nexperia 74HCT245D,653", pos=(U_X["U3"], U_Y, -90)),
    "U4": dict(lib="74xx:74HC245", value="74HCT245D", fp="Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm",
               lcsc="C5979", mpn="Nexperia 74HCT245D,653", pos=(U_X["U4"], U_Y, -90)),
    "C1": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (U_X["U2"] + 7.62, 46.215, 90)),
    "C2": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (U_X["U3"] + 7.62, 46.215, 90)),
    "C3": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (U_X["U4"] + 7.62, 46.215, 90)),
    "R1": R("10k", "C25804", "UNI-ROYAL 0603WAF1002T5E", (U_X["U3"] + 7.62, 39.23, 90)),
    "R2": R("33R", "C23140", "UNI-ROYAL 0603WAF330JT5E", (22.86 + DX, 50.025, 90)),
    "R3": R("33R", "C23140", "UNI-ROYAL 0603WAF330JT5E", (25.4 + DX, 50.025, 90)),
    "R4": R("33R", "C23140", "UNI-ROYAL 0603WAF330JT5E", (27.94 + DX, 50.025, 90)),
    "J1": dict(lib="Connector_Generic:Conn_02x15_Odd_Even", value="TILE 2x15 box header",
               fp="Connector_IDC:IDC-Header_2x15_P2.54mm_Vertical", lcsc=None,
               mpn="2x15 2.54mm shrouded box header, straight, IEC 60603-13 keyed", pos=(J1_ORIGIN[0], J1_ORIGIN[1], 90)),
    # ---------------- USB-C PD input
    "J4": dict(lib="Connector:USB_C_Receptacle_USB2.0_16P", value="USB-C PD IN (20V)",
               fp="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", lcsc="C165948",
               mpn="Korean Hroparts TYPE-C-31-M-12", pos=(4.05, USB_Y, -90)),
    "U6": dict(lib="dmg1083:CH221K", value="CH221K", fp="Package_TO_SOT_SMD:SOT-23-6",
               lcsc="C5125736", mpn="WCH CH221K", pos=(16.5, 19.0, 0)),
    "R10": R("1k", "C21190", "UNI-ROYAL 0603WAF1001T5E", (13.97, 17.78, 90)),     # VBUS -> CH221K VDD
    "C10": C("1uF", "C15849", "Samsung CL10A105KB8NNNC", (13.97, 21.59, 90)),     # VDD
    "R11": R("200k", "C25811", "UNI-ROYAL 0603WAF2003T5E", (19.05, 22.86, 90)),  # CFG -> 20 V
    "R12": R("5.1k", "C23186", "UNI-ROYAL 0603WAF5101T5E", (15.24, 23.5, 90)),   # CC1 Rd
    "R13": R("5.1k", "C23186", "UNI-ROYAL 0603WAF5101T5E", (17.15, 23.5, 90)),   # CC2 Rd
    "D2": dict(lib="Device:D_TVS", value="SMAJ24A", fp="Diode_SMD:D_SMA", lcsc="C90510",
               mpn="SMAJ24A unidirectional TVS", pos=(11.43, 21.0, -90)),
    # ---------------- TPS56A37 tile converter (20 V -> 5.1 V, 8 A)
    "U5": dict(lib="dmg1083:TPS56A37", value="TPS56A37RPAR", fp="dmg1083:Texas_RPA0010A_VQFN-HR-10_3x3mm",
               lcsc="C22392669", mpn="TI TPS56A37RPAR", pos=(ux, uy, 0)),
    "C12": C("10uF 50V", "C13585", "Samsung CL31A106KBHNNNE", (ux + 2.6, 13.335, 0), C1206),
    "C13": C("10uF 50V", "C13585", "Samsung CL31A106KBHNNNE", (ux + 2.6, 15.875, 0), C1206),
    "C14": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (ux + 2.25, 17.78, 0)),
    "C15": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (ux + 3.0, 23.6, 90)),   # BOOT-SW
    "R14": R("220k", "C22961", "UNI-ROYAL 0603WAF2203T5E", (20.32, 15.24, 90)),   # EN top (VBUS)
    "R15": R("20k", "C4184", "UNI-ROYAL 0603WAF2002T5E", (22.23, 15.24, 90)),  # EN bottom
    "R16": R("52.3k", "C23198", "UNI-ROYAL 0603WAF5232T5E", (22.23, 18.42, 90)),  # MODE
    "C16": C("47nF", "C1622", "Samsung CL10B473KB8NNNC", (22.23, 22.86, 90)),     # SS
    "R17": R("75k", "C23242", "UNI-ROYAL 0603WAF7502T5E", (20.32, 18.42, 90)),    # FB top
    "R18": R("10k", "C25804", "UNI-ROYAL 0603WAF1002T5E", (20.32, 21.59, 90)),    # FB bottom
    "C17": C("150pF", "C1594", "FH 0603B151K500NT", (18.42, 18.42, 90)),          # FF across R17
    "R19": R("100k", "C25803", "UNI-ROYAL 0603WAF1003T5E", (40.0, 35.56, 0)),     # PG pull-up to 3V3
    "L1": dict(lib="Device:L", value="3.3uH 22A", fp="dmg1083:L_KOHER_MDA1365",
               lcsc="C2847580", mpn="KOHER MDA1365-3R3M", pos=(L1_XY[0], L1_XY[1], -90)),
    "C20": C("47uF 10V", "C96123", "Samsung CL31A476MPHNNNE", (8.89, 44.45, 90), C1206),
    "C21": C("47uF 10V", "C96123", "Samsung CL31A476MPHNNNE", (11.43, 44.45, 90), C1206),
    "C22": C("47uF 10V", "C96123", "Samsung CL31A476MPHNNNE", (13.97, 44.45, 90), C1206),
    "C23": C("47uF 10V", "C96123", "Samsung CL31A476MPHNNNE", (16.51, 44.45, 90), C1206),
    "C26": C("22uF 25V", "C12891", "Samsung CL31A226KAHNNNE", (24.0, 44.45, -90), C1206),
    "C27": C("22uF 25V", "C12891", "Samsung CL31A226KAHNNNE", (26.5, 44.45, -90), C1206),
    "C28": C("22uF 25V", "C12891", "Samsung CL31A226KAHNNNE", (29.0, 44.45, -90), C1206),
    "C29": C("22uF 25V", "C12891", "Samsung CL31A226KAHNNNE", (31.5, 44.45, -90), C1206),
    "J2": dict(lib="Connector_Generic:Conn_01x02", value="TILE 5V OUT",
               fp="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-2-5.08_1x02_P5.08mm_Horizontal",
               lcsc=None, mpn="2-pin 5.08mm screw terminal rated >=15 A (Phoenix MKDS 3/2-5,08, 24 A, or clone)",
               pos=(6.35, 49.53, -90)),
    "D4": dict(lib="Device:LED", value="TILE 5V", fp="LED_SMD:LED_0603_1608Metric", lcsc="C2286",
               mpn="KT-0603R red", pos=(34.29, 50.8, 0)),
    "R20": R("1k", "C21190", "UNI-ROYAL 0603WAF1001T5E", (34.29, 48.26, 0)),
    # ---------------- AP63205 logic supply (VBUS -> 5 V, 2 A)
    "U7": dict(lib="Regulator_Switching:AP63205WU", value="AP63205WU", fp="Package_TO_SOT_SMD:TSOT-23-6",
               lcsc="C2071056", mpn="Diodes AP63205WU-7", pos=(34.29, 4.445, 0)),
    "C30": C("10uF 50V", "C13585", "Samsung CL31A106KBHNNNE", (30.48, 4.445, 90), C1206),
    "C31": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (36.83, 1.905, 0)),       # BST
    "L2": dict(lib="Device:L", value="4.7uH", fp="Inductor_SMD:L_Sunlord_SWPA4030S", lcsc="C57269",
               mpn="Sunlord SWPA4030S4R7MT", pos=(38.1, 6.35, 0)),
    "C32": C("22uF 25V", "C12891", "Samsung CL31A226KAHNNNE", (43.18, 3.81, 0), C1206),
    "C33": C("22uF 25V", "C12891", "Samsung CL31A226KAHNNNE", (48.26, 3.81, 0), C1206),
    # ---------------- VBUS sense -> GPIO8
    "R21": R("100k", "C25803", "UNI-ROYAL 0603WAF1003T5E", (30.48, 8.89, 90)),
    "R22": R("10k", "C25804", "UNI-ROYAL 0603WAF1002T5E", (30.48, 11.43, 90)),
    "C34": C("100nF", "C14663", "Yageo CC0603KRX7R9BB104", (32.39, 11.43, 90)),
}
for i, (x, y) in enumerate(HOLES):
    PARTS["H%d" % (i + 1)] = dict(lib="Mechanical:MountingHole", value="M3",
                                  fp="MountingHole:MountingHole_3.2mm_M3", lcsc=None, mpn="M3 mounting hole", pos=(x, y, 0))


# ---------------------------------------------------------------- final placement (overrides the dict above)
_PLACE = {
    "U6": (13.97, 25.4, 0), "R10": (15.0, 16.6, 0), "C10": (11.0, 30.5, 0), "R11": (14.6, 30.5, 0),
    "R12": (11.0, 28.4, 0), "R13": (14.6, 28.4, 0), "D2": (11.43, 19.5, -90),
    "C12": (ux + 2.6, 13.1, 0), "C13": (ux + 2.6, 15.5, 0), "C14": (ux + 2.25, 17.45, 0), "C15": (ux + 3.3, 22.4, 180),
    "R15": (21.3, 14.2, 180), "R14": (21.3, 15.8, 0), "R16": (21.3, 17.4, 180), "R18": (21.3, 20.6, 180),
    "C16": (18.3, 22.2, 180), "R17": (18.3, 17.4, 0), "C17": (18.3, 19.0, 0), "R19": (40.0, 35.56, 0),
    "C20": (14.0, 44.45, -90), "C21": (16.5, 44.45, -90), "C22": (19.0, 44.45, -90), "C23": (21.5, 44.45, -90),
    "J2": (34.2, 57.4, 0),
    "R20": (29.0, 51.2, 90), "D4": (29.0, 54.2, 90),
    "U7": (44.5, 3.8, 0), "C30": (40.6, 3.8, -90), "C31": (47.6, 1.5, 0), "L2": (49.6, 4.7, 0),
    "C32": (54.5, 3.8, 0), "C33": (59.2, 3.8, 0),
    "R21": (64.5, 27.9, 0), "R22": (68.0, 27.9, 0), "C34": (71.5, 27.9, 0),
}
for _r, _p in _PLACE.items():
    PARTS[_r]["pos"] = _p


# ---------------------------------------------------------------- power copper (F.Cu polygons, board coords)
# Router keeps other nets out of these; KiCad fills them (solid pad connection).


def zone_rects():
    """List of (net, polygon) for the power copper on F.Cu."""
    ya, yb = USB_Y - 2.45, USB_Y + 2.45          # USB-C VBUS pad rows
    l1y = L1_XY[1]
    z = []
    # VBUS (top): band along the top edge fed by vias from the bottom-layer USB patch, right-hand bar
    # down to the U5 VIN comb.
    z.append(("VBUS", [(10.0, 2.4), (32.0, 2.4), (32.0, uy + 0.63), (ux + 0.6, uy + 0.63), (ux + 0.6, uy - 1.45),
                       (28.8, uy - 1.45), (28.8, 7.4), (10.0, 7.4)]))
    # GND input-loop copper above U5, reaching the top end of the PGND pad
    z.append(("GND", [(23.8, 9.6), (28.4, 9.6), (28.4, uy - 1.75), (ux + 0.25, uy - 1.75), (ux + 0.25, uy - 1.2),
                      (ux - 0.6, uy - 1.2), (ux - 0.6, uy - 1.75), (23.8, uy - 1.75)]))
    # SW node: U5 SW pad (neck) down to the L1 top pad; right-hand lobe for the BOOT cap (C15 pad 1)
    z.append(("SW", [(ux - 0.15, uy + 0.4), (ux + 0.6, uy + 0.4), (ux + 0.6, 23.0), (ux + 3.35, 23.0),
                     (ux + 3.35, 21.85), (ux + 4.6, 21.85), (ux + 4.6, l1y - 3.9), (ux - 2.7, l1y - 3.9),
                     (ux - 2.7, 23.0), (ux - 0.15, 23.0)]))
    # +5V_TILE: L1 bottom pad -> output caps -> J2 pin 1
    # +5V_TILE: L1 bottom pad -> output caps -> strip down the right side to J2 pin 2 (bottom edge)
    z.append(("+5V_TILE", [(ux - 3.0, l1y + 3.7), (ux + 3.0, l1y + 3.7), (ux + 3.0, 37.8), (41.8, 37.8), (41.8, 58.2),
                           (39.0, 58.2), (39.0, 43.3), (12.6, 43.3), (12.6, 37.8), (ux - 3.0, 37.8)]))
    return z


# Hand-placed escapes for the 0.5 mm-pitch TPS56A37 pins (end on the 0.635 mm router grid).
ESCAPES = {
    ("U5", "1"): [(ux - 1.4, uy - 0.75), (24.0, uy - 0.75), (23.495, 19.05)],     # EN
    ("U5", "2"): [(ux - 1.4, uy - 0.25), (24.0, uy - 0.25), (23.495, 20.32)],     # FB
    ("U5", "4"): [(ux - 1.4, uy + 0.75), (24.0, uy + 0.75), (23.495, 21.59)],     # PG
    ("U5", "10"): [(ux - 0.93, uy - 1.4), (24.3, uy - 1.4), (23.495, 18.415)],    # MODE
    ("U5", "5"): [(ux - 0.93, uy + 1.4), (24.3, uy + 1.4), (23.495, 22.225)],     # SS
}
ESCAPE_VIAS = set()

# ---- USB-C fan-out (power + data on one port). Pad ends at x = 8.82; pads 0.5 mm pitch.
#   VBUS pads -> vias (0.6/0.3) straight behind -> bottom-layer VBUS patch -> vias up into the top band.
#   D+ (A6,B6) joined on top around A7; D- A7 drops through a 0.5/0.2 via inside that loop and joins B7
#   on the bottom; CC1/CC2 leave straight back. All fan-out traces 0.15 mm.
_yv1, _yv2 = USB_Y - 2.45, USB_Y + 2.45
USB_TRACKS = [
    ("VBUS", [(8.2, _yv1), (10.5, _yv1)], 0.5, "F"),
    ("VBUS", [(8.2, _yv2), (10.5, _yv2)], 0.5, "F"),
    ("USB_DP", [(8.2, USB_Y - 0.25), (10.3, USB_Y - 0.25), (10.3, USB_Y + 0.75), (8.2, USB_Y + 0.75)], 0.15, "F"),
    ("USB_DP", [(10.3, USB_Y + 0.25), (12.065, 12.7)], 0.15, "F"),
    ("USB_DM", [(8.2, USB_Y + 0.25), (9.55, USB_Y + 0.25)], 0.15, "F"),
    ("USB_DM", [(8.2, USB_Y - 0.75), (10.5, USB_Y - 0.75)], 0.15, "F"),
    ("USB_DM", [(9.55, USB_Y + 0.25), (10.5, USB_Y - 0.75)], 0.15, "B"),
    ("USB_DM", [(10.5, USB_Y - 0.75), (12.065, 11.43)], 0.15, "F"),
    ("CC1", [(8.2, USB_Y - 1.25), (9.3, USB_Y - 1.25), (10.16, 10.795), (12.065, 10.795)], 0.15, "F"),
    ("CC2", [(8.2, USB_Y + 1.75), (11.43, USB_Y + 1.75), (12.065, 14.605)], 0.15, "F"),
    ("VBUS", [(17.0, 8.6), (17.0, 7.0)], 0.5, "F"),                         # TVS cathode -> top band
]
USB_VIAS = ([("VBUS", x, y, 0.6, 0.3) for x in (9.6, 10.5) for y in (_yv1, _yv2)] +
            [("USB_DM", 9.55, USB_Y + 0.25, 0.5, 0.2), ("USB_DM", 10.5, USB_Y - 0.75, 0.5, 0.2)] +
            [("VBUS", x, y, 0.6, 0.3) for x in (11.2, 12.4, 13.6) for y in (3.6, 4.8, 6.0)] +
            [])
# router start points for the fan-out nets (end of the fixed traces), and pads already served
VIRTUAL_CELLS = {"USB_DP": [("F", 12.065, 12.7)], "USB_DM": [("F", 12.065, 11.43)],
                 "CC1": [("F", 12.065, 10.795)], "CC2": [("F", 12.065, 14.605)]}
PADS_DONE = {("J4", p) for p in ("A4", "A9", "B4", "B9", "A5", "B5", "A6", "A7", "B6", "B7")} | {("D2", "1"), ("U1", "41")}
B_ZONES = [("VBUS", [(9.0, 3.0), (14.2, 3.0), (14.2, 10.3), (12.4, 10.3), (12.4, 16.0), (9.0, 16.0)])]
NO_ROUTE_UNDER = ("J4",)
PADS_DONE_EXTRA = {("U1", "41")}
# power-section passives: references live on the fab layer / assembly files (no room on silk)
HIDE_REF = tuple("R%d" % i for i in range(10, 32)) + tuple("C%d" % i for i in range(10, 44))
REF_POS = {"U5": (U5_XY[0] + 2.6, U5_XY[1] - 0.2, 90, 0.8), "L1": (L1_XY[0], L1_XY[1], 0, 1.0),
           "L2": (49.6, 4.7, 0, 0.8), "U7": (44.5, 6.6, 0, 0.8), "U6": (13.97, 23.2, 0, 0.8),
           "D2": (9.0, 19.5, 90, 0.8), "U8": (68.0, 7.0, 0, 0.8), "SW1": (68.0, 24.2, 0, 0.8), "SW2": (90.0, 27.3, 0, 0.8), "D4": (42.4, 48.26, 90, 0.8),
           "J4": (6.0, 5.6, 0, 0.8)}

# Fixed short traces (net, polyline): BOOT pin 7 -> C15 pad 2
FIXED_TRACKS = [("GND", [(ux - 1.4, uy + 0.25), (ux - 0.2, uy + 0.25)]),   # AGND -> PGND, single point
                ("GND", [(11.775, 30.5), (11.775, 31.75)]),                # C10 GND -> via
                ("GND", [(U_X["U4"] - 5.715, U_Y - 4.65), (U_X["U4"] - 0.635, U_Y - 4.65)]),  # U4 pins 10..6 (unused A)
                ("GND", [(U_X["U4"] - 3.175, U_Y - 4.65), (U_X["U4"] - 3.175, U_Y - 2.7)]),   # ...to a via under U4
                ("BOOT", [(ux + 0.87, uy + 1.4), (ux + 0.87, uy + 1.8), (ux + 3.3 - 0.775, 22.4)])]

GND_VIAS = ([(24.4 + 1.3 * i, 10.3 + 1.3 * j) for i in range(2) for j in range(6)] +
            [(14.0 + 2.5 * i, 47.4) for i in range(4)] + [(24.0, 47.4), (26.5, 47.4), (29.0, 47.4), (31.5, 47.4), (36.7, 54.0)] +

            [(11.775, 31.75), (U_X["U4"] - 3.175, U_Y - 2.7)])


# ---------------------------------------------------------------- netlist
def build_nets():
    conn = {r: {} for r in PARTS}
    nc = set()

    def c(ref, pin, net):
        conn[ref][str(pin)] = net

    # DevKit
    for p in devkit_pad("GND"):
        c("U1", p, "GND")
    c("U1", devkit_pad("3V3")[0], "+3V3")
    c("U1", devkit_pad("EN")[0], "ESP_EN")
    c("U1", devkit_pad(0)[0], "ESP_BOOT")
    c("U1", devkit_pad(19)[0], "USB_DM")
    c("U1", devkit_pad(20)[0], "USB_DP")
    # 3.3 V: AMS1117-3.3 from the logic 5 V (1 GND, 2 VO (+tab), 3 VI)
    c("U8", 1, "GND")
    c("U8", 2, "+3V3")
    c("U8", 3, "+5V")
    c("C40", 1, "+5V")
    c("C40", 2, "GND")
    for cc in ("C41", "C42"):
        c(cc, 1, "+3V3")
        c(cc, 2, "GND")
    # EN: 10k pull-up + 1uF (Espressif HW design guide), RESET button; BOOT button on GPIO0 + 10k pull-up
    c("R30", 1, "+3V3")
    c("R30", 2, "ESP_EN")
    c("C43", 1, "ESP_EN")
    c("C43", 2, "GND")
    c("SW1", 1, "ESP_EN")
    c("SW1", 2, "GND")
    c("SW2", 1, "ESP_BOOT")
    c("SW2", 2, "GND")

    for g in J3_GPIOS:
        c("U1", devkit_pad(g)[0], "GPIO%d" % g)
    c("U1", devkit_pad(OE_GPIO)[0], "BUF_OE")
    c("U1", devkit_pad(VBUS_SENSE_GPIO)[0], "VBUS_SENSE")
    c("U1", devkit_pad(TILE_PG_GPIO)[0], "TILE_PG")
    for name, gpio, tpin, u in SIGNALS:
        uu, k = CHANNELS[name]
        c("U1", devkit_pad(gpio)[0], name + "_3V3")
        c(uu, k + 1, name + "_3V3")
        if name in SERIES_R:
            r = SERIES_R[name]
            c(uu, 19 - k, name + "_BUF")
            c(r, 2, name + "_BUF")
            c(r, 1, name + "_5V")
        else:
            c(uu, 19 - k, name + "_5V")
        c("J1", tpin, name + "_5V")
    for u in ("U2", "U3", "U4"):
        c(u, 20, "+5V")
        c(u, 1, "+5V")
        c(u, 10, "GND")
        c(u, 19, "BUF_OE")
    used = set(CHANNELS.values())
    for u in ("U2", "U3", "U4"):
        for k in range(1, 9):
            if (u, k) not in used:
                c(u, k + 1, "GND")
                nc.add((u, str(19 - k)))
    for cap in ("C1", "C2", "C3"):
        c(cap, 1, "+5V")
        c(cap, 2, "GND")
    c("R1", 1, "BUF_OE")
    c("R1", 2, "+5V")
    for p in J1_GND:
        c("J1", p, "GND")
    for p in J1_NC:
        nc.add(("J1", str(p)))

    # USB-C
    for p in ("A1", "A12", "B1", "B12", "SH"):
        c("J4", p, "GND")
    for p in ("A4", "A9", "B4", "B9"):
        c("J4", p, "VBUS")
    c("J4", "A5", "CC1")
    c("J4", "B5", "CC2")
    for p in ("A6", "B6"):
        c("J4", p, "USB_DP")
    for p in ("A7", "B7"):
        c("J4", p, "USB_DM")
    for p in ("A8", "B8"):
        nc.add(("J4", p))
    # CH221K (WCH reference: VBUS-1k-VDD, 1uF; Rset 200k on CFG = 20 V; 5.1k Rd on CC1/CC2)
    c("U6", 1, "PD_VDD")
    c("U6", 2, "GND")
    c("U6", 3, None)
    nc.add(("U6", "3"))
    c("U6", 4, "CC1")
    c("U6", 5, "CC2")
    c("U6", 6, "PD_CFG")
    c("R10", 1, "VBUS")
    c("R10", 2, "PD_VDD")
    c("C10", 1, "PD_VDD")
    c("C10", 2, "GND")
    c("R11", 1, "PD_CFG")
    c("R11", 2, "GND")
    c("R12", 1, "CC1")
    c("R12", 2, "GND")
    c("R13", 1, "CC2")
    c("R13", 2, "GND")
    c("D2", 1, "VBUS")   # cathode
    c("D2", 2, "GND")
    # TPS56A37
    c("U5", 8, "VBUS")
    c("U5", 9, "GND")
    c("U5", 3, "GND")
    c("U5", 6, "SW")
    c("U5", 7, "BOOT")
    c("U5", 1, "BUCK_EN")
    c("U5", 2, "BUCK_FB")
    c("U5", 4, "TILE_PG")
    c("U5", 5, "BUCK_SS")
    c("U5", 10, "BUCK_MODE")
    for cc in ("C12", "C13", "C14"):
        c(cc, 1, "GND")
        c(cc, 2, "VBUS")
    c("C15", 1, "SW")
    c("C15", 2, "BOOT")
    c("R14", 1, "VBUS")
    c("R14", 2, "BUCK_EN")
    c("R15", 1, "BUCK_EN")
    c("R15", 2, "GND")
    c("R16", 1, "BUCK_MODE")
    c("R16", 2, "GND")
    c("C16", 1, "BUCK_SS")
    c("C16", 2, "GND")
    c("R17", 1, "+5V_TILE")
    c("R17", 2, "BUCK_FB")
    c("C17", 1, "+5V_TILE")
    c("C17", 2, "BUCK_FB")
    c("R18", 1, "BUCK_FB")
    c("R18", 2, "GND")
    c("R19", 1, "+3V3")
    c("R19", 2, "TILE_PG")
    c("L1", 1, "SW")
    c("L1", 2, "+5V_TILE")
    for cc in ("C20", "C21", "C22", "C23", "C26", "C27", "C28", "C29"):
        c(cc, 1, "+5V_TILE")
        c(cc, 2, "GND")
    c("J2", 1, "GND")        # left screw (bottom-edge terminal)
    c("J2", 2, "+5V_TILE")   # right screw, next to J1
    c("R20", 1, "GPIO11")       # status LED: GPIO11 (active high, PWM-able) -> 1k -> red LED
    c("R20", 2, "LED_STATUS")
    c("U1", devkit_pad(11)[0], "GPIO11")
    c("D4", 2, "LED_STATUS")  # anode
    c("D4", 1, "GND")       # cathode
    # AP63205 (pins: 1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 BST); FB of the fixed-5V part goes to VOUT
    c("U7", 1, "+5V")
    c("U7", 2, "VBUS")
    c("U7", 3, "VBUS")
    c("U7", 4, "GND")
    c("U7", 5, "SW_LOGIC")
    c("U7", 6, "BST_LOGIC")
    c("C30", 1, "VBUS")
    c("C30", 2, "GND")
    c("C31", 1, "BST_LOGIC")
    c("C31", 2, "SW_LOGIC")
    c("L2", 1, "SW_LOGIC")
    c("L2", 2, "+5V")
    for cc in ("C32", "C33"):
        c(cc, 1, "+5V")
        c(cc, 2, "GND")
    # VBUS sense: 100k / 10k -> GPIO8 (21 V -> 1.9 V)
    c("R21", 1, "VBUS")
    c("R21", 2, "VBUS_SENSE")
    c("R22", 1, "VBUS_SENSE")
    c("R22", 2, "GND")
    c("C34", 1, "VBUS_SENSE")
    c("C34", 2, "GND")

    for i in range(1, 42):
        if str(i) not in conn["U1"]:
            nc.add(("U1", str(i)))
    for r in conn:
        for p in [p for p, n in conn[r].items() if n is None]:
            del conn[r][p]
    return conn, nc


CONN, NC = build_nets()

# Render-only stand-in 3D models (KiCad ships none for these footprints); no effect on fab outputs.
_M = "${KICAD10_3DMODEL_DIR}/"
MODEL_3D = {
    "L1": (_M + "Inductor_SMD.3dshapes/L_Changjiang_FXL1365.step", 0),
    "U5": (_M + "Package_DFN_QFN.3dshapes/QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm.step", 0),
    "J4": (_M + "Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step", 0),
}

# v0.4 placement of the module support parts: keep the module's left/bottom pin fan-out clear
for _r, _p in {"U8": (56.5, 11.5, 0), "C40": (51.8, 11.5, 90), "C41": (70.4, 7.65, 0), "C42": (73.5, 7.65, 0),
               "R30": (68.6, 10.5, 0), "C43": (65.8, 10.5, 0), "SW1": (47.0, 13.0, 0),
               "SW2": (97.0, 45.5, 90)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"U8": (56.5, 16.2, 0, 0.8), "SW1": (47.0, 9.6, 0, 0.8), "SW2": (97.0, 50.6, 0, 0.8)})

for _r, _p in {"D2": (19.0, 9.3, 0), "R10": (13.6, 9.2, -90)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"D2": (19.0, 11.6, 0, 0.8)})

# no top-layer routing or vias under the WROOM body (castellated pads + GND EPAD underneath)
NO_ROUTE_RECTS = [(MODULE_XY[0] - 8.0, 0.5, MODULE_XY[0] + 8.0, MODULE_XY[1] + 12.0)]

# rotated-module support placement: decoupling above pins 1-2 (top row, right end), EN parts by RESET,
# VBUS divider in the free area right of the converter, BOOT button on the right edge below the keep-out.
for _r, _p in {"C42": (93.0, 8.3, 0), "C41": (93.0, 6.3, 0), "R30": (50.5, 16.0, 0), "C43": (50.5, 18.0, 0),
               "R21": (34.0, 9.6, 90), "R22": (34.0, 12.6, 90), "C34": (35.9, 12.6, 90),
               "SW2": (97.0, 48.0, 90)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"SW2": (97.0, 53.1, 0, 0.8)})

# long cross-board nets go first while the board is empty
ROUTE_FIRST = ["USB_DP", "USB_DM", "VBUS_SENSE", "TILE_PG", "CC1", "CC2", "ESP_EN"]

# antenna-up module above the 245s: logic buck beside the VBUS band, LDO + caps left of the module,
# EN/RESET and VBUS divider in the free strip right of the converter, BOOT on the right.
for _r, _p in {"C30": (34.0, 3.6, 0), "U7": (37.4, 3.9, 0), "C31": (40.3, 4.5, 90), "L2": (37.3, 8.7, 0),
               "C32": (34.4, 13.2, 0), "C33": (38.9, 13.2, 0),
               "U8": (44.6, 10.7, 0), "C40": (41.5, 16.5, 90), "C41": (52.2, 9.26, 0), "C42": (55.0, 9.26, 0),
               "R21": (34.0, 17.0, 90), "R22": (34.0, 20.0, 90), "C34": (35.9, 20.0, 90),
               "R30": (38.8, 23.6, 0), "C43": (38.8, 25.6, 0), "SW1": (36.6, 30.4, 0),
               "SW2": (93.0, 20.0, 0)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"L2": (37.3, 8.7, 0, 0.8), "U7": (37.4, 6.2, 0, 0.8), "U8": (44.6, 15.2, 0, 0.8),
                "SW1": (36.6, 34.0, 0, 0.8), "SW2": (93.0, 24.0, 0, 0.8)})

# v0.4 placement fixes (courtyard/clearance) after the first Freerouting pass
for _r, _p in {"C30": (33.6, 4.4, -90), "U7": (37.3, 4.4, 0), "C32": (34.0, 13.2, 0), "C33": (34.0, 15.7, 0),
               "R21": (34.0, 19.6, 90), "R22": (34.0, 22.6, 90), "C34": (35.9, 22.6, 90),
               "R30": (38.8, 24.4, 0), "C43": (38.8, 26.2, 0), "SW1": (36.6, 31.4, 0), "R19": (43.0, 34.8, 0),
               "C41": (52.6, 9.26, 0), "C42": (55.4, 9.0, 90)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"U7": (37.3, 6.9, 0, 0.8), "SW1": (36.6, 35.0, 0, 0.8)})

REF_POS.update({"U7": (37.3, 1.2, 0, 0.8)})

# USB-C GND pads (A1/B12, A12/B1): fixed stub to a GND via just outside the bottom VBUS patch
FIXED_TRACKS = list(FIXED_TRACKS) + [("GND", [(8.2, USB_Y - 3.25), (8.6, USB_Y - 4.15)]),
                                     ("GND", [(8.2, USB_Y + 3.25), (8.6, USB_Y + 4.15)])]
GND_VIAS = list(GND_VIAS) + [(8.6, USB_Y - 4.15), (8.6, USB_Y + 4.15)]
PADS_DONE = set(PADS_DONE) | {("J4", p) for p in ("A1", "B12", "A12", "B1")} | {("U5", "3")}

# ---------------- v0.5: drop RESET (EN keeps 10k/1uF power-on reset) and C26-C29 (bank is now 4x 47 uF)
for _r in ("SW1", "C26", "C27", "C28", "C29"):
    PARTS.pop(_r, None)
    CONN.pop(_r, None)
    NC.difference_update({k for k in NC if k[0] == _r})
for _r, _p in {"C20": (20.0, 44.45, -90), "C21": (22.5, 44.45, -90), "C22": (25.0, 44.45, -90),
               "C23": (27.5, 44.45, -90)}.items():
    PARTS[_r]["pos"] = _p
GND_VIAS = [v for v in GND_VIAS if not (abs(v[1] - 47.4) < 0.01)] + [(20.0 + 2.5 * i, 47.4) for i in range(4)]
# readable reference designators beside (never under) their parts; power-area passives stay on fab only
REF_POS.update({
    "U1": (MODULE_XY[0] - 10.4, MODULE_XY[1] + 12.6, 0, 0.8),
    "U2": (U_X["U2"] - 7.6, U_Y, 90, 0.8), "U3": (U_X["U3"] - 7.3, U_Y - 2.0, 90, 0.8),
    "U4": (U_X["U4"] + 7.4, U_Y - 2.0, 90, 0.8),
    "U5": (U5_XY[0] + 2.6, U5_XY[1] - 0.2, 90, 0.8),
    "L1": (L1_XY[0] - 7.3, L1_XY[1], 90, 0.8), "L2": (34.3, 8.7, 90, 0.8),
    "D4": (27.2, 54.2, 0, 0.8), "J1": (J1_ORIGIN[0] + 42.4, J1_ORIGIN[1] - 1.3, 0, 0.8),
    "J2": (PARTS["J2"]["pos"][0] - 6.2, PARTS["J2"]["pos"][1] + 4.0, 0, 0.8),
    "SW2": (93.0, 24.0, 0, 0.8),
})
MODEL_3D["SW2"] = ("${KICAD10_3DMODEL_DIR}/Button_Switch_SMD.3dshapes/SW_SPST_PTS645Sx43SMTR92.step", 0)

# ---------------- v0.6: status LED on GPIO11, narrower board (BOOT + title + LED moved beside the module)
PARTS["D4"]["value"] = "STATUS"
for _r, _p in {"SW2": (84.5, 12.2, 0), "D4": (90.6, 34.4, 0), "R20": (87.6, 34.4, 0)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"SW2": (84.5, 16.4, 0, 0.8), "D4": (92.9, 34.4, 0, 0.8)})

# ---------------- v0.7: 71 mm tall (JLC standard PCBA: every side > 70 mm, no edge rails), 91 mm wide.
# Everything above is the v0.6 layout; map it into the new frame region by region:
#   power block (x < 42.5)       -> down 7.5 mm (clears the antenna keep-out band, which can now reach further left)
#   logic block (x >= 42.5)      -> left 6 mm; module + its neighbours down 1.5 mm (2 mm from the top edge),
#                                   245 row down 4.5, series resistors down 6, J1 down 7.5 (still on the bottom edge)
#   J2 moves under the output-cap bank, beside J1; +5V_TILE copper rewritten for that.
_DXL = -6.0


def _T(x, y):
    if x < 42.5:
        return (x, y + 7.5)
    if y < 33.0:
        return (x + _DXL, y + 1.5)
    if y < 49.5:
        return (x + _DXL, y + 4.5)
    if y < 53.0:
        return (x + _DXL, y + 6.0)
    return (x + _DXL, y + 7.5)


def _Tpts(pts):
    return [_T(x, y) for (x, y) in pts]


_OLD_ZONES = zone_rects()
_NEW_ZONES = [(n, _Tpts(p)) for n, p in _OLD_ZONES if n != "+5V_TILE"]
_J2_PIN2_X = 30.3
_NEW_ZONES.append(("+5V_TILE", [(23.0, 42.45), (29.0, 42.45), (29.0, 45.3), (31.7, 45.3), (31.7, 66.2),
                                (28.9, 66.2), (28.9, 50.8), (12.6, 50.8), (12.6, 45.3), (23.0, 45.3)]))


def zone_rects():
    return [(n, list(p)) for n, p in _NEW_ZONES]


for _r, _p in PARTS.items():
    if _r.startswith("H"):
        continue
    _x, _y, _a = _p["pos"]
    _nx, _ny = _T(_x, _y)
    _p["pos"] = (round(_nx, 3), round(_ny, 3), _a)
REF_POS = {k: _T(v[0], v[1]) + tuple(v[2:]) for k, v in REF_POS.items()}
B_ZONES = [(n, _Tpts(p)) for n, p in B_ZONES]
USB_TRACKS = [(n, _Tpts(p), w, l) for (n, p, w, l) in USB_TRACKS]
USB_VIAS = [(n,) + _T(x, y) + (d, dr) for (n, x, y, d, dr) in USB_VIAS]
FIXED_TRACKS = [(n, _Tpts(p)) for n, p in FIXED_TRACKS]
GND_VIAS = [_T(x, y) for (x, y) in GND_VIAS if not (x < 42.5 and y >= 50.0)]
ESCAPES = {k: _Tpts(v) for k, v in ESCAPES.items()}
VIRTUAL_CELLS = {k: [(l,) + _T(x, y) for (l, x, y) in v] for k, v in VIRTUAL_CELLS.items()}

# anchors in the new frame (gen_pcb derives labels/refs from these)
BOARD_W = 91.0
BOARD_H = 71.0
MODULE_XY = _T(*MODULE_XY)
U_X = {k: v + _DXL for k, v in U_X.items()}
U_Y = U_Y + 4.5
J1_ORIGIN = _T(*J1_ORIGIN)
USB_Y = USB_Y + 7.5
U5_XY = _T(*U5_XY)
L1_XY = _T(*L1_XY)
HOLES = [(3.175, 3.81), (BOARD_W - 3.175, 3.81), (3.175, BOARD_H - 3.81), (BOARD_W - 3.175, BOARD_H - 3.81)]
for _i, (_x, _y) in enumerate(HOLES):
    PARTS["H%d" % (_i + 1)]["pos"] = (_x, _y, 0)
NO_ROUTE_RECTS = [(MODULE_XY[0] - 8.0, 2.0, MODULE_XY[0] + 8.0, MODULE_XY[1] + 12.0)]

# hand placement in the new frame: 3V3 LDO group between the logic buck and the module's left pin row
for _r, _p in {"J2": (_J2_PIN2_X - 5.08, BOARD_H - 6.1, 0),
               "C41": (48.6, 11.4, 90), "C42": (46.8, 11.4, 90),
               "U8": (44.8, 18.0, 0), "C40": (41.6, 24.2, 90),
               "R19": (44.0, 30.0, 0)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"U8": (46.5, 22.6, 0, 0.8),
                "J2": (PARTS["J2"]["pos"][0] - 6.2, PARTS["J2"]["pos"][1] + 4.0, 0, 0.8)})
# logic-buck input: C30 pad 1 -> U7 VIN (pins 2/3), fixed (Freerouting left this 3 mm hop open)
FIXED_TRACKS = list(FIXED_TRACKS) + [("VBUS", [(33.6, 10.42), (34.6, 11.9), (36.16, 11.9), (36.16, 12.85)])]
FIXED_TRACKS = list(FIXED_TRACKS) + [
    ("VBUS", [(31.6, 10.42), (33.6, 10.42)]),                                   # VBUS band -> C30 pad 1
    ("USB_DP", [_T(10.3, 13.45), _T(12.03, 13.45), _T(13.43, 14.85), _T(16.5, 14.85)]),   # D+ escape (v0.6 path)
]

# ---------------- v0.8: module back flush with the top edge (0.5 mm, as v0.6); everything else as v0.7
MODULE_XY = (MODULE_XY[0], MODULE_XY[1] - 1.5)
PARTS["U1"]["pos"] = (MODULE_XY[0], MODULE_XY[1], 0)
REF_POS["U1"] = (REF_POS["U1"][0], REF_POS["U1"][1] - 1.5) + tuple(REF_POS["U1"][2:])
NO_ROUTE_RECTS = [(MODULE_XY[0] - 8.0, 0.5, MODULE_XY[0] + 8.0, MODULE_XY[1] + 12.0)]

# ---------------- v0.9: tile-5V output stage for 10 A on 1 oz copper
# J2 centred under L1 (x = 26): pin 1 (GND) 23.46, pin 2 (+) 28.54. The + pour is 6 mm wide all the way from
# the L1 pad to J2 pin 2; the 4x 47 uF caps straddle its left edge (+ pad in the pour, GND pad outside);
# a reserved B.Cu GND corridor (x 22.6-30) carries the return from J2 / caps up to U5's PGND vias.
_L1X = L1_XY[0]
PARTS["J2"]["pos"] = (_L1X - 2.54, BOARD_H - 6.1, 0)
for _i, _r in enumerate(("C20", "C21", "C22", "C23")):
    PARTS[_r]["pos"] = (24.9, 47.6 + 2.5 * _i, 180)       # pad 1 (+) right, pad 2 (GND) left
REF_POS["J2"] = (PARTS["J2"]["pos"][0] - 6.2, PARTS["J2"]["pos"][1] + 4.0, 0, 0.8)
_NEW_ZONES = [(n, p) for n, p in _NEW_ZONES if n != "+5V_TILE"]
_NEW_ZONES.append(("+5V_TILE", [(_L1X - 4.0, 42.45), (_L1X + 5.8, 42.45), (_L1X + 5.8, 66.4),
                                (_L1X - 0.2, 66.4), (_L1X - 0.2, 46.3), (_L1X - 4.0, 46.3)]))
B_ZONES = list(B_ZONES) + [("GND", [(22.6, 16.9), (30.0, 16.9), (30.0, 67.6), (22.6, 67.6)])]
# GND stitching: beside each cap's GND pad, and along the corridor
GND_VIAS = [v for v in GND_VIAS if not (abs(v[1] - 54.9) < 0.05 and 19.0 < v[0] < 29.0)]
GND_VIAS += [(21.9, 47.6 + 2.5 * i) for i in range(4)] + [(21.9, 58.4), (24.3, 58.4)]
# C40 (LDO input cap) GND pad tied straight to U8's GND pin on F.Cu (its pour island could get boxed in by signals)
FIXED_TRACKS = list(FIXED_TRACKS) + [("GND", [(41.6, 23.25), (40.2, 23.25), (40.2, 15.7), (41.65, 15.7)])]
PADS_DONE = set(PADS_DONE) | {("C40", "2")}

# ---------------- v0.10: module rotated -90 deg, antenna flush on the RIGHT (71 mm) edge
# JLC puts its 5 mm assembly rails on the 91 mm (top/bottom) edges, so the antenna moves to a rail-free edge.
# Rotated pin rows: top = pins 1-14 (1 at the antenna end), left = 15-26, bottom = 27-40.
# Keep-out (footprint rule area) becomes a copper-free band x 84.5-91, y = module centre +/- 24.
MODULE_XY = (BOARD_W - 0.5 - 12.75, 16.5)
PARTS["U1"]["pos"] = (MODULE_XY[0], MODULE_XY[1], -90)
_mx, _my = MODULE_XY
HOLES = [HOLES[0], (58.0, 3.81), HOLES[2], HOLES[3]]     # top-right corner is inside the antenna keep-out
for _i, (_x, _y) in enumerate(HOLES):
    PARTS["H%d" % (_i + 1)]["pos"] = (_x, _y, 0)
for _r, _p in {
        # 3V3 decoupling + EN RC in the strip above the module's top pin row (pins 2 = 3V3, 3 = EN)
        "C41": (82.6, 4.3, 90), "C42": (80.4, 4.3, 90), "R30": (78.2, 4.3, 90), "C43": (76.2, 4.3, 90),
        # LDO left of the module, BOOT near GPIO0 (pin 27, bottom-left), status LED, PG pull-up
        "U8": (56.0, 12.0, 0), "C40": (52.0, 17.6, 90),
        "SW2": (60.5, 30.2, 0), "R20": (51.0, 36.0, 0), "D4": (54.0, 36.0, 0),
        "R19": (44.0, 30.0, 0)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"U1": (_mx - 14.6, _my - 9.6, 0, 0.8), "U8": (56.0, 16.9, 0, 0.8),
                "SW2": (60.5, 34.4, 0, 0.8), "D4": (56.3, 36.0, 0, 0.8)})
NO_ROUTE_RECTS = [(_mx - 13.0, _my - 9.0, _mx + 12.75, _my + 9.0)]
TITLE_XY = (55.0, 22.4)
FIXED_TRACKS = [t for t in FIXED_TRACKS if t[1][0] != (41.6, 23.25)]     # v0.9 C40 tie (C40 moved)
FIXED_TRACKS = list(FIXED_TRACKS) + [("GND", [(52.0, 16.65), (50.6, 16.65), (50.6, 9.7), (52.85, 9.7)])]
# BOOT button + status LED GND tied by a fixed F.Cu spine to the LDO GND (their pour pocket gets fenced by signals)
FIXED_TRACKS = list(FIXED_TRACKS) + [
    ("GND", [(53.21, 36.0), (53.21, 34.4), (50.0, 34.4), (50.0, 16.65), (50.6, 16.65)]),
    ("GND", [(63.5, 32.08), (50.0, 32.08)]),
    ("GND", [(8.6, USB_Y - 4.15), (8.6, 8.4)]),        # USB-C A1/B12 GND via -> top-left main pour on F
]
PADS_DONE = set(PADS_DONE) | {("SW2", "2"), ("D4", "1")}

# ---------------- v0.11: module centred on its keep-out (keep-out y 0-48, symmetric about the module),
# 245 row + its passives 4 mm left (clear of the keep-out band x >= 84.5), BOOT moved above the module.
MODULE_XY = (MODULE_XY[0], 24.0)
PARTS["U1"]["pos"] = (MODULE_XY[0], MODULE_XY[1], -90)
_mx, _my = MODULE_XY
_D245 = -4.0
for _r in ("U2", "U3", "U4", "C1", "C2", "C3", "R1", "R2", "R3", "R4"):
    _x, _y, _a = PARTS[_r]["pos"]
    PARTS[_r]["pos"] = (_x + _D245, _y, _a)
U_X = {k: v + _D245 for k, v in U_X.items()}
for _r in ("U2", "U3", "U4"):
    if _r in REF_POS:
        REF_POS[_r] = (REF_POS[_r][0] + _D245,) + tuple(REF_POS[_r][1:])


def _in245(x, y):
    return x >= 34.0 and 37.0 < y < 56.0


FIXED_TRACKS = [(n, [((x + _D245) if _in245(x, y) else x, y) for (x, y) in pts]) for n, pts in FIXED_TRACKS]
GND_VIAS = [((x + _D245) if _in245(x, y) else x, y) for (x, y) in GND_VIAS]
# BOOT above the module (top-left), decoupling/EN parts closer to the top pin row
for _r, _p in {"SW2": (69.0, 8.5, 0), "C41": (82.6, 11.4, 90), "C42": (80.4, 11.4, 90),
               "R30": (78.2, 11.4, 90), "C43": (76.2, 11.4, 90)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"U1": (_mx - 14.6, _my - 9.6, 0, 0.8), "SW2": (69.0, 12.7, 0, 0.8)})
NO_ROUTE_RECTS = [(_mx - 13.0, _my - 9.0, _mx + 12.75, _my + 9.0)]
FIXED_TRACKS = [t for t in FIXED_TRACKS if t[1][0] != (63.5, 32.08)]          # v0.10 SW2 GND tie
FIXED_TRACKS += [("GND", [(66.0, 10.38), (72.0, 10.38)]), ("GND", [(69.0, 10.38), (69.0, 12.9)])]
GND_VIAS = list(GND_VIAS) + [(69.0, 12.9)]

# ---------------- v0.12: all four mounting holes back in the corners.
# Keep-out top must clear the top-right hole's courtyard (y <= 7.26): module centre y = 31.6 -> keep-out y 7.6-55.6,
# still symmetric (24 mm each side). 245 row + passives down 3.5 mm for a ~4 mm escape channel under the module;
# R2-R4 into the gap above J1.
MODULE_XY = (MODULE_XY[0], 31.6)
PARTS["U1"]["pos"] = (MODULE_XY[0], MODULE_XY[1], -90)
_mx, _my = MODULE_XY
_DY245 = 3.5
for _r in ("U2", "U3", "U4", "C1", "C2", "C3", "R1"):
    _x, _y, _a = PARTS[_r]["pos"]
    PARTS[_r]["pos"] = (_x, _y + _DY245, _a)
for _r in ("R2", "R3", "R4"):
    _x, _y, _a = PARTS[_r]["pos"]
    PARTS[_r]["pos"] = (_x, 58.0, _a)
U_Y = U_Y + _DY245
for _r in ("U2", "U3", "U4"):
    if _r in REF_POS:
        REF_POS[_r] = (REF_POS[_r][0], REF_POS[_r][1] + _DY245) + tuple(REF_POS[_r][2:])
FIXED_TRACKS = [(n, [(x, (y + _DY245) if _in245(x, y) else y) for (x, y) in pts]) for n, pts in FIXED_TRACKS]
GND_VIAS = [(x, (y + _DY245) if _in245(x, y) else y) for (x, y) in GND_VIAS]
HOLES = [(3.175, 3.81), (BOARD_W - 3.175, 3.81), (3.175, BOARD_H - 3.81), (BOARD_W - 3.175, BOARD_H - 3.81)]
for _i, (_x, _y) in enumerate(HOLES):
    PARTS["H%d" % (_i + 1)]["pos"] = (_x, _y, 0)
# parts above the module: decoupling/EN right above the top pin row, BOOT above them
for _r, _p in {"C41": (82.6, 18.6, 90), "C42": (80.4, 18.6, 90), "R30": (78.2, 18.6, 90), "C43": (76.2, 18.6, 90),
               "SW2": (69.0, 12.0, 0)}.items():
    PARTS[_r]["pos"] = _p
REF_POS.update({"U1": (_mx - 14.6, _my - 9.6, 0, 0.8), "SW2": (69.0, 16.2, 0, 0.8)})
NO_ROUTE_RECTS = [(_mx - 13.0, _my - 9.0, _mx + 12.75, _my + 9.0)]
FIXED_TRACKS = [t for t in FIXED_TRACKS if t[1][0] not in ((66.0, 10.38), (69.0, 10.38))]
FIXED_TRACKS += [("GND", [(66.0, 13.88), (72.0, 13.88)]), ("GND", [(69.0, 13.88), (69.0, 16.4)])]
GND_VIAS = [v for v in GND_VIAS if v != (69.0, 12.9)] + [(69.0, 16.4)]
# 245 GND pins (pin 10, top-left of each) chained under the IC bodies: U2 (reaches the main pour) -> U3 -> U4
FIXED_TRACKS += [
    ("GND", [(36.355, 45.895), (36.355, 50.545), (50.6, 50.545), (50.6, 47.4), (52.865, 47.4), (52.865, 45.895)]),
    ("GND", [(52.865, 45.895), (52.865, 50.545), (67.3, 50.545), (67.3, 47.4), (69.375, 47.4), (69.375, 45.895)]),
]
TITLE_XY = (55.0, 26.5)
