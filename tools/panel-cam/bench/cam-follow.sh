#!/bin/bash
# Flashes a firmware that says `HOLD <name> ...` over RTT whenever it holds a screen (the
# name is the first word after HOLD: the rest, a source location or a timing, is dropped), and
# photographs each hold with the S20 on the place. Without CAM_SESSION it brings the
# camera page up itself; with CAM_SESSION=1 it runs inside cam-session.sh.
#   [CAM_SESSION=1] cam-follow.sh <elf> <tag> [--until NAME] [seconds]
# Under the bench lock and a signed hold (bench_take.py).
set -u
ELF=${1:?elf}; TAG=${2:?tag}; UNTIL=${4:-the_tour_is_over}; MAXS=${5:-600}
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT
P=$PANEL_CAM_PHONE
A() { adb -s "$P" "$@"; }
D=$C/$TAG; mkdir -p "$D"
RTT=$D/rtt.log
grab() { curl -s -o "$3" -w '%{http_code}' --max-time "${4:-15}" -X POST "http://127.0.0.1:$PANEL_CAM_PORT/grab?kind=$1${2:-}"; }
# A still, tried until one comes: a page that missed one frame must not end the run.
still() { local code; for _ in 1 2 3; do code=$(grab still '' "$1"); [ "$code" = 200 ] && [ -s "$1" ] && { echo 200; return; }; sleep 1; done; echo "$code"; }
echo "== $TAG at $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo "   image sha256 $(sha256sum "$ELF" | cut -c1-16), $(basename "$ELF")"
SRV=""
if [ -n "${CAM_SESSION:-}" ]; then
    live=1
else
    python3 $TOOLS/server.py --port $PANEL_CAM_PORT --out $C > $D/server.log 2>&1 &
    SRV=$!
    sleep 1
    A reverse tcp:$PANEL_CAM_PORT tcp:$PANEL_CAM_PORT > /dev/null
    A shell input keyevent KEYCODE_WAKEUP
    A shell am start -n com.android.chrome/com.google.android.apps.chrome.Main > /dev/null 2>&1
    live=0
    for _ in 1 2 3 4 5 6; do
        sleep 2
        [ "$(grab video '&torch=0' "$D/00-torch-off.jpg" 8)" = 200 ] && [ -s "$D/00-torch-off.jpg" ] && { live=1; break; }
        A shell am start -a android.intent.action.VIEW -d http://127.0.0.1:$PANEL_CAM_PORT/ com.android.chrome > /dev/null 2>&1
    done
fi
if [ "$live" != 1 ]; then
    echo "   FAIL: the page in the phone's browser does not answer; not touching the board"
    [ -n "$SRV" ] && { kill "$SRV" 2>/dev/null; wait "$SRV" 2>/dev/null; A reverse --remove tcp:$PANEL_CAM_PORT 2>/dev/null; }
    exit 3
fi
probe-rs run --chip STM32F469NIHx --probe $PANEL_CAM_PROBE "$ELF" > "$RTT" 2>&1 &
PR=$!
echo "   probe-rs pid $PR (the camera server: ${SRV:-the session one}) — the only PIDs this script signals"
n=0; last=""
end=$((SECONDS + MAXS))
while [ $SECONDS -lt $end ]; do
    name=$(grep -a 'HOLD ' "$RTT" 2>/dev/null | tail -1 | sed 's/.*HOLD //; s/ .*//; s/[^A-Za-z0-9]/_/g')
    if [ -n "$name" ] && [ "$name" != "$last" ]; then
        # The camera's auto-exposure settles in two to three seconds after a card changes, and a still
        # takes about a second and a half, and a bright card after a dark one is still settling at 3.5:
        # the firmware holds each card for twelve.
        last=$name; n=$((n + 1)); sleep ${SETTLE:-6}
        code=$(still "$D/$(printf '%02d' $n)-$name.jpg")
        printf '   %02d %-28s HTTP %s\n' "$n" "$name" "$code"
        [ "$name" = "$UNTIL" ] && break
    fi
    kill -0 "$PR" 2>/dev/null || { echo "   probe-rs left: $(tail -1 "$RTT" | cut -c1-100)"; break; }
    sleep 0.5
done
sleep 1
kill -INT "$PR" 2>/dev/null && echo "   SIGINT to probe-rs"
for _ in 1 2 3 4 5; do kill -0 "$PR" 2>/dev/null || break; sleep 2; done
kill -0 "$PR" 2>/dev/null && kill "$PR"
wait "$PR" 2>/dev/null
find "$D" -name '*.jpg' -size -2k -delete 2>/dev/null
[ -n "$SRV" ] && { kill "$SRV" 2>/dev/null; wait "$SRV" 2>/dev/null; A reverse --remove tcp:$PANEL_CAM_PORT 2>/dev/null; }
echo "   $(ls "$D" | grep -c '\.jpg$') photographs in $D"
echo "== $TAG done at $(date -u '+%H:%M:%SZ')"
