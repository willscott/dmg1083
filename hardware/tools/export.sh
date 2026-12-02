#!/bin/zsh
# Exports for review + JLCPCB. Run after build.sh (needs clean ERC/DRC).
set -e
HERE=${0:A:h}
ROOT=${HERE:h}
K=~/Applications/KiCad/KiCad.app/Contents
KPY=$K/Frameworks/Python.framework/Versions/Current/bin/python3
KCLI=$K/MacOS/kicad-cli
NAME=dmg1083_driver
TAG=${NAME}_v0.12
cd $ROOT/kicad

# refuse to export unless ERC and DRC are clean
grep -q "ERC messages: 0 " erc.rpt || { echo "ERC not clean"; exit 1; }
grep -q "Found 0 DRC violations" drc.rpt && grep -q "Found 0 unconnected pads" drc.rpt || { echo "DRC not clean"; exit 1; }

mkdir -p $ROOT/docs $ROOT/fab/jlc $ROOT/fab/gerbers
rm -f $ROOT/fab/gerbers/*(N)

# review docs
$KCLI sch export pdf -o $ROOT/docs/${NAME}_schematic.pdf $NAME.kicad_sch
$KCLI pcb render --side top --quality high -w 2000 -h 1700 -o $ROOT/docs/${NAME}_render_top.png $NAME.kicad_pcb >/dev/null
$KCLI pcb render --side bottom --quality high -w 2000 -h 1700 -o $ROOT/docs/${NAME}_render_bottom.png $NAME.kicad_pcb >/dev/null
$KCLI pcb render --side top --quality high --perspective --rotate '-40,0,25' --zoom 0.9 -w 2000 -h 1500 -o $ROOT/docs/${NAME}_render_iso.png $NAME.kicad_pcb >/dev/null
$KCLI pcb export pdf --mode-multipage --ibt --drill-shape-opt 2 \
  -l F.Cu,F.SilkS,F.Fab,Edge.Cuts,Dwgs.User -o $ROOT/docs/${NAME}_layout.pdf $NAME.kicad_pcb >/dev/null || \
  $KCLI pcb export pdf --mode-single --drill-shape-opt 2 -l F.Cu,F.SilkS,F.Fab,Edge.Cuts,Dwgs.User -o $ROOT/docs/${NAME}_layout.pdf $NAME.kicad_pcb >/dev/null
# 1:1 fit-check print: pads with real drill holes, DevKit outline (F.Fab), edge, scale bar
$KCLI pcb export pdf --mode-single --black-and-white --scale 1 --drill-shape-opt 2 --sp \
  -l F.Mask,F.Fab,F.SilkS,Edge.Cuts,Dwgs.User -o $ROOT/docs/${NAME}_print_1to1.pdf $NAME.kicad_pcb >/dev/null

# fabrication: gerbers + drill (drill/place origin = board bottom-left), JLC BOM/CPL
$KCLI pcb export gerbers --use-drill-file-origin --no-protel-ext \
  -l F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
  -o $ROOT/fab/gerbers/ $NAME.kicad_pcb >/dev/null
$KCLI pcb export drill --drill-origin plot --format excellon --excellon-units mm --excellon-separate-th \
  -o $ROOT/fab/gerbers/ $NAME.kicad_pcb >/dev/null
$KCLI pcb export pos --format csv --units mm --side front --smd-only --use-drill-file-origin \
  -o $ROOT/fab/jlc/pos_kicad.csv $NAME.kicad_pcb >/dev/null
$KPY $HERE/jlc_files.py && $KPY $HERE/cpl_check.py | tail -1
$KCLI sch export bom -o $ROOT/fab/bom_full.csv \
  --fields 'Reference,Value,Footprint,LCSC,MPN,Assembly,${QUANTITY}' --labels 'Ref,Value,Footprint,LCSC,MPN,Assembly,Qty' \
  --group-by Value,Footprint,LCSC $NAME.kicad_sch >/dev/null

cd $ROOT/fab
rm -f jlc/${TAG}_gerbers.zip ${TAG}_jlc.zip
(cd gerbers && zip -q -j ../jlc/${TAG}_gerbers.zip *)
zip -q -j ${TAG}_jlc.zip jlc/${TAG}_gerbers.zip jlc/bom_jlc.csv jlc/cpl_jlc.csv hand_solder_parts.csv
ls -la $ROOT/docs $ROOT/fab $ROOT/fab/jlc $ROOT/fab/gerbers
