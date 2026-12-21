#!/bin/bash
# The measuring cards in both formats, under the camera, then measured. Inside a
# cam-session (CAM_SESSION=1) whose zoom is the one the cards are photographed at.
#   bench-run.sh <tag>
#
# First the calibration cards, each held half a minute, give the rig file: geometry from
# the panel's own edge line, upright from the corner mark. Then the DSI host's own
# patterns, then each format's fifteen cards, twelve seconds a card, each photographed
# six seconds in. The report lands in $PANEL_CAM_OUT/bench-<tag>/report.md.
set -u
TAG=${1:?tag}
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT; V=$PANEL_CAM_ELFS; B=$HERE
R=$REPO/hil-screens/target/screens
export CAM_SESSION=1
bash $HERE/cam-follow.sh $V/white_card calib-$TAG --until still_black 130
python3 $TOOLS/camcalib.py $C/calib-$TAG/01-still_white.jpg $C/calib-$TAG/02-still_edges.jpg $C/calib-$TAG/03-still_corner.jpg --quad $C/rig.json || echo "   FAIL: no rig file; measuring with the old one"
# The DSI host's own bars and BER pattern, under the same quad: link and panel without the framebuffer.
bash $HERE/cam-follow.sh $V/dsi_pattern dsi-$TAG --until dsi_off 120
for fmt in rgb888 rgb565; do
    E=$V/panel_bench; [ $fmt = rgb565 ] && E=$V/panel_bench_565
    bash $HERE/cam-follow.sh $E bench-$TAG-$fmt --until ${fmt}_corner 200
done
mkdir -p $C/bench-$TAG && rm -f $C/bench-$TAG/*.jpg
cp $C/bench-$TAG-rgb888/*.jpg $C/bench-$TAG/ 2>/dev/null; cp $C/bench-$TAG-rgb565/*.jpg $C/bench-$TAG/ 2>/dev/null
python3 $TOOLS/panelbench.py $C/bench-$TAG --quad $C/rig.json --renders $R > $C/bench-$TAG/report.md 2> $C/bench-$TAG/measure.err
echo "   report: $C/bench-$TAG/report.md ($(wc -l < $C/bench-$TAG/report.md) lines; stderr $(wc -c < $C/bench-$TAG/measure.err) bytes)"
