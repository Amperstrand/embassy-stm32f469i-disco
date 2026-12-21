#!/bin/bash
# The QR stream under the camera: calibrated in this session at its zoom, then the stream
# decoded by the page and recorded. Inside a cam-session.   qr-session.sh <tag> [native]
set -u
TAG=${1:?tag}; NATIVE=${2:-}
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT; V=$PANEL_CAM_ELFS; B=$HERE
export CAM_SESSION=1
bash $HERE/cam-follow.sh $V/white_card calib-$TAG --until still_black 130
python3 $TOOLS/camcalib.py $C/calib-$TAG/01-still_white.jpg $C/calib-$TAG/02-still_edges.jpg $C/calib-$TAG/03-still_corner.jpg --quad $C/rig.json || echo "   FAIL: no rig file; the crop will be wrong"
: # the page posts its means once, at its start: keep them
bash $HERE/qr-stream-run.sh $TAG $NATIVE
echo "   the page's means:"; tail -1 $C/capabilities.json 2>/dev/null | cut -c1-400
