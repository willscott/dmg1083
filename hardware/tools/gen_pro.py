"""Write kicad/dmg1083_driver.kicad_pro (based on KiCad's bundled template JSON)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402
from gen_sch import SHEET_UUID  # noqa: E402

KI = os.path.expanduser("~/Applications/KiCad/KiCad.app/Contents/SharedSupport")
ROOT = os.path.join(os.path.dirname(__file__), "..", "kicad")

d = json.load(open(os.path.join(KI, "template", "Arduino_Nano", "Arduino_Nano.kicad_pro")))
d["meta"]["filename"] = D.PROJECT + ".kicad_pro"
d["sheets"] = [[SHEET_UUID, "Root"]]
d.pop("boards", None)

# ERC: allow tri-state (74HC245 A pins) tied to power-input nets (unused U4 inputs -> GND)
PM = d["erc"]["pin_map"]
TRI, PWR_IN = 3, 7
PM[TRI][PWR_IN] = 0
PM[PWR_IN][TRI] = 0
PWR_OUT = 8  # GND PWR_FLAG vs the same tied-off A inputs (DIR is fixed high, so A is input-only)
PM[TRI][PWR_OUT] = 0
PM[PWR_OUT][TRI] = 0

ds = d["board"]["design_settings"]
r = ds["rules"]
r.update({
    "min_clearance": 0.15,
    "min_track_width": 0.15,
    "min_via_diameter": 0.45,
    "min_via_annular_width": 0.13,
    "min_through_hole_diameter": 0.2,
    "min_copper_edge_clearance": 0.3,
    "min_hole_clearance": 0.25,
    "min_hole_to_hole": 0.45,
    "min_silk_clearance": 0.0,
    "min_text_height": 0.8,
    "min_text_thickness": 0.12,
    "min_connection": 0.1,
    "min_resolved_spokes": 1,
})
ds["track_widths"] = [0.0, 0.25, 0.4, 0.5]
ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3}]
sev = ds["rule_severities"]
# the DevKit footprint is a socket pair; the module itself is not on the board
sev["lib_footprint_issues"] = "ignore"
sev["lib_footprint_mismatch"] = "ignore"

base = dict(d["net_settings"]["classes"][0])
base.update({"name": "Default", "clearance": 0.15, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3})
pwr = dict(base)
pwr.update({"name": "Power", "clearance": 0.15, "track_width": 0.5, "priority": 0})
plane = dict(base)
plane.update({"name": "Plane", "priority": 1})
d["net_settings"]["classes"] = [base, pwr, plane]
d["net_settings"]["netclass_patterns"] = [{"netclass": "Power", "pattern": p}
                                          for p in ("+5V", "VBUS", "+5V_TILE", "SW_LOGIC", "+3V3")] + \
    [{"netclass": "Plane", "pattern": p} for p in ("GND", "SW", "BOOT")]
# FR_FIRST="A,B": pre-pass for Freerouting -- every other routable net goes into class "Late" (ignored)
_first = [n for n in os.environ.get("FR_FIRST", "").split(",") if n]
if _first:
    late = dict(base)
    late.update({"name": "Late", "priority": 2})
    d["net_settings"]["classes"].append(late)
    _skip = set(_first) | {"GND", "SW", "BOOT"}
    _all = sorted({n for pins in D.CONN.values() for n in pins.values()})
    d["net_settings"]["netclass_patterns"] = [x for x in d["net_settings"]["netclass_patterns"]
                                              if x["netclass"] == "Plane"] + \
        [{"netclass": "Late", "pattern": pre + n} for n in _all if n not in _skip for pre in ("", "/")]
d["text_variables"] = {"REV": D.REV, "DATE": D.DATE}

with open(os.path.join(ROOT, D.PROJECT + ".kicad_pro"), "w") as f:
    json.dump(d, f, indent=2)
print("project written")

