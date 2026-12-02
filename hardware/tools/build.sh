#!/bin/zsh
# Full regenerate: library -> schematic -> ERC -> netlist -> PCB (place+route+pour) -> DRC
set -e
HERE=${0:A:h}
ROOT=$HERE/..
K=~/Applications/KiCad/KiCad.app/Contents
KPY=$K/Frameworks/Python.framework/Versions/Current/bin/python3
KCLI=$K/MacOS/kicad-cli
cd $ROOT
$KPY $HERE/gen_lib.py
$KPY $HERE/gen_sch.py
$KPY $HERE/gen_pro.py
cd kicad
$KCLI sch erc --severity-all --exit-code-violations -o erc.rpt dmg1083_driver.kicad_sch
$KCLI sch export netlist --format kicadsexpr -o dmg1083_driver.net dmg1083_driver.kicad_sch
cd ..
$KPY $HERE/gen_pcb.py 2>&1 | grep -v -E "assert|wxApp"
$KPY $HERE/gen_pro.py   # SaveBoard rewrites the .kicad_pro; restore our rules/netclasses
cd kicad
$KCLI pcb drc --severity-all --schematic-parity -o drc.rpt dmg1083_driver.kicad_pcb || true
grep -E "^\*\* Found" drc.rpt
grep -E "^\[" drc.rpt | sed 's/\]:.*/]/' | sort | uniq -c || true
