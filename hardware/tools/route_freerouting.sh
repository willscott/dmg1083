#!/bin/zsh
# v0.4 routing with Freerouting (github.com/freerouting/freerouting v2.5.0, in ../../tools/freerouting/)
#   1. schematic + ERC + netlist, placed board with fixed geometry -> DSN
#   2. Freerouting headless -> SES   (GND/SW/BOOT ignored: pours + fixed traces handle them)
#   3. import SES, refill zones, DRC, netlist check, exports
set -e
HERE=${0:A:h}
ROOT=${HERE:h}
K=~/Applications/KiCad/KiCad.app/Contents
KPY=$K/Frameworks/Python.framework/Versions/Current/bin/python3
KCLI=$K/MacOS/kicad-cli
JAR=${ROOT:h}/tools/freerouting/freerouting-2.5.0.jar
cd $ROOT
$KPY $HERE/gen_lib.py
$KPY $HERE/gen_sch.py
FR_FIRST= $KPY $HERE/gen_pro.py
(cd kicad && $KCLI sch erc --severity-all --exit-code-violations -o erc.rpt dmg1083_driver.kicad_sch \
   && $KCLI sch export netlist --format kicadsexpr -o dmg1083_driver.net dmg1083_driver.kicad_sch)
if [[ -n "$FR_FIRST" ]]; then          # pre-pass: route only these nets first, then lock them
  FR_FIRST=$FR_FIRST $KPY $HERE/gen_pro.py
  $KPY $HERE/fr_prep.py 2>&1 | grep -v -E "assert|wxApp"
  java -jar $JAR -de kicad/dmg1083_driver.dsn -do kicad/pre.ses -inc Plane,Late \
       --router.autorouter.max_passes=${FR_PASSES:-60} --gui.enabled=false | grep -E "stage completed"
  FR_FIRST= $KPY $HERE/gen_pro.py
  python3 $HERE/ses_keep.py kicad/pre.ses kicad/pre_keep.ses $FR_FIRST
  export FR_PRE_SES=$ROOT/kicad/pre_keep.ses
fi
$KPY $HERE/fr_prep.py 2>&1 | grep -v -E "assert|wxApp"
java -jar $JAR -de kicad/dmg1083_driver.dsn -do kicad/dmg1083_driver.ses -inc Plane \
     --router.autorouter.max_passes=${FR_PASSES:-60} --gui.enabled=false
$KPY $HERE/fr_finish.py 2>&1 | grep -v -E "assert|wxApp"
FR_FIRST= $KPY $HERE/gen_pro.py
cd kicad
$KCLI pcb drc --severity-all --schematic-parity -o drc.rpt dmg1083_driver.kicad_pcb || true
grep -E "^\*\* Found" drc.rpt
grep -E "^\[" drc.rpt | sed 's/\]:.*/]/' | sort | uniq -c || true
cd ..
$KPY $HERE/verify.py 2>&1 | grep -E "FAIL|failure"
