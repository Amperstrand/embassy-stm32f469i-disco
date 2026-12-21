#!/bin/bash
# What the phone's video sees of a held code, and whether its recorder delivers:
# a still, a video frame, five seconds of the page's decoding, a five-second recording.
# Inside a cam-session at the zoom of the rig file.   qr-diag.sh
set -u
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT; V=$PANEL_CAM_ELFS; B=$HERE
D=$C/qr-diag; mkdir -p $D; rm -f $D/*
CROP=$(python3 $TOOLS/qr-crop.py $C/rig.json 462)
echo "   crop $CROP"
probe-rs run --chip STM32F469NIHx --probe $PANEL_CAM_PROBE $V/qr_static > $D/rtt.log 2>&1 &
PR=$!
for _ in $(seq 1 120); do grep -q 'HOLD qr_static_v13_l_6px' $D/rtt.log 2>/dev/null && break; sleep 0.25; done
sleep 3
code=$(curl -s -o $D/still.jpg -w '%{http_code}' --max-time 15 -X POST "http://127.0.0.1:$PANEL_CAM_PORT/grab?kind=still"); echo "   still HTTP $code, $(stat -c %s $D/still.jpg 2>/dev/null) bytes"
code=$(curl -s -o $D/video.jpg -w '%{http_code}' --max-time 10 -X POST "http://127.0.0.1:$PANEL_CAM_PORT/grab?kind=video"); echo "   video frame HTTP $code, $(stat -c %s $D/video.jpg 2>/dev/null) bytes"
rm -f $C/decodes.jsonl
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?decode=on&crop=$CROP" --max-time 5; sleep 5
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?decode=off" --max-time 5; sleep 1
[ -f $C/decodes.jsonl ] && { echo "   the page decoded $(grep -vc '#mark' $C/decodes.jsonl) times in 5 s of a held code"; mv $C/decodes.jsonl $D/; } || echo "   the page decoded nothing"
rm -f $C/recording-*.webm
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?record=on" --max-time 5; sleep 5
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?record=off" --max-time 5
for _ in $(seq 1 20); do ls $C/recording-*.webm >/dev/null 2>&1 && break; sleep 1; done
REC=$(ls -t $C/recording-*.webm 2>/dev/null | head -1); [ -n "$REC" ] && { mv "$REC" $D/recording.webm; echo "   recording: $(stat -c %s $D/recording.webm) bytes, $(ffprobe -v error -show_entries stream=width,height,avg_frame_rate,duration -of csv=p=0 $D/recording.webm)"; } || echo "   no recording came"
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/grab?kind=video&wait=5" --max-time 8
kill -INT $PR 2>/dev/null; sleep 2; kill -0 $PR 2>/dev/null && kill $PR; wait $PR 2>/dev/null
