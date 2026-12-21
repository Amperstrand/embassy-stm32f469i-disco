#!/bin/bash
# Phase 2, under the camera: which LEDs it sees, the DSI host's own patterns, the static QR
# codes decoded from their photographs. Inside a cam-session.   phase2-run.sh <tag>
set -u
TAG=${1:?tag}
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT; V=$PANEL_CAM_ELFS; B=$HERE
export CAM_SESSION=1
bash $HERE/cam-follow.sh $V/led_probe leds-$TAG --until leds_on 40
bash $HERE/cam-follow.sh $V/dsi_pattern dsi-$TAG --until dsi_off 120
bash $HERE/cam-follow.sh $V/qr_static qr-static-$TAG --until qr_static_v20_l_3px 150
echo "== the static codes, decoded on the host:"
python3 $TOOLS/qr-check.py $C/qr-static-$TAG 2>&1 | cut -c1-220
