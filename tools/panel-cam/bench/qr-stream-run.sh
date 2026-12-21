#!/bin/bash
# The QR stream, decoded by the phone's page and recorded by it: inside a cam-session whose
# zoom the rig file was calibrated at.   qr-stream-run.sh <tag> [native]
#   native: the phone's BarcodeDetector instead of jsQR, when it has one.
set -u
TAG=${1:?tag}; NATIVE=${2:-}
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT; V=$PANEL_CAM_ELFS; B=$HERE
D=$C/qr-stream-$TAG; mkdir -p $D
SIDE=462
CROP=$(python3 $TOOLS/qr-crop.py $C/rig.json $SIDE)
echo "   crop $CROP of the video frame, for a code of $SIDE panel px"
rm -f $C/decodes.jsonl $C/recording-*.webm
probe-rs run --chip STM32F469NIHx --probe $PANEL_CAM_PROBE $V/qr_stream > $D/rtt.log 2>&1 &
PR=$!
for _ in $(seq 1 80); do grep -q 'HOLD qr_inplace_fps2' $D/rtt.log 2>/dev/null && break; sleep 0.25; done
T0=$(date +%s.%N)
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?decode=on&record=on&crop=$CROP${NATIVE:+&native=on}" --max-time 5
N=0
RATES=(2 4 6 8 12 16)
for mode in inplace swapped; do
for k in 0 1 2 3 4 5; do
    curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?mark=qr_${mode}_fps${RATES[$k]}" --max-time 5
    # the firmware's phases are ten seconds from its first HOLD line, which was read within a quarter second
    sleep $(python3 -c "import time; print(max(0.05, $T0 + ($N + 1) * 10 - time.time()))")
    N=$((N + 1))
done
done
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?decode=off&record=off" --max-time 5
for _ in $(seq 1 20); do ls $C/recording-*.webm >/dev/null 2>&1 && break; sleep 1; done
sleep 1
kill -INT $PR 2>/dev/null; sleep 2; kill -0 $PR 2>/dev/null && kill $PR; wait $PR 2>/dev/null
[ -f $C/decodes.jsonl ] && mv $C/decodes.jsonl $D/
REC=$(ls -t $C/recording-*.webm 2>/dev/null | head -1); [ -n "$REC" ] && mv "$REC" $D/recording.webm
echo "== what the page decoded:"
[ -f $D/decodes.jsonl ] && python3 $TOOLS/qr-rate.py $D | cut -c1-200 || echo "   no decodes came"
echo "== what the recording holds:"
[ -f $D/recording.webm ] && python3 $TOOLS/qr-tearing.py $D/recording.webm --crop $CROP | cut -c1-200 || echo "   no recording came"
