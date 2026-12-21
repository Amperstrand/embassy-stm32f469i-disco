#!/bin/bash
# Draw-to-photon latency: the latency firmware under the camera at zoom 1 (the board's LEDs
# are in view there), recorded for forty seconds. Inside a cam-session at zoom 1.   latency-run.sh
set -u
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT; V=$PANEL_CAM_ELFS; B=$HERE
D=$C/latency; mkdir -p $D; rm -f $D/*
rm -f $C/recording-*.webm
probe-rs run --chip STM32F469NIHx --probe $PANEL_CAM_PROBE $V/latency > $D/rtt.log 2>&1 &
PR=$!
sleep 4
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?record=on" --max-time 5; sleep 40
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?record=off" --max-time 5
for _ in $(seq 1 30); do ls $C/recording-*.webm >/dev/null 2>&1 && break; sleep 1; done
sleep 1
kill -INT $PR 2>/dev/null; sleep 2; kill -0 $PR 2>/dev/null && kill $PR; wait $PR 2>/dev/null
REC=$(ls -t $C/recording-*.webm 2>/dev/null | head -1); [ -n "$REC" ] && mv "$REC" $D/recording.webm
echo "   flips logged: $(grep -ac 'FLIP' $D/rtt.log); draw of the band: $(grep -a 'FLIP' $D/rtt.log | sed 's/.*draw_us=//' | sort -n | awk '{a[NR]=$1} END {print "median", a[int(NR/2)+1], "us, max", a[NR]}')"
python3 $TOOLS/latency.py $D/recording.webm
