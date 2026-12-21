#!/bin/bash
# One signed hold for a whole phase of the unattended session: the camera page up, the
# torch off, the rig calibrated from a drawn screen, then the command given run with
# the place held.   cam-session.sh <est> <purpose> <command...>
set -u
EST=${1:?est}; PURPOSE=${2:?purpose}; shift 2
. "$(dirname "$(readlink -f "$0")")"/env.sh; C=$PANEL_CAM_OUT
P=$PANEL_CAM_PHONE
A() { adb -s "$P" "$@"; }
echo "== session: $PURPOSE at $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
labgrid-client -p f469-specter-film set-comment "panel-bench~est=$EST~$PURPOSE $(date -u '+%Y-%m-%d')" >/dev/null 2>&1
python3 $TOOLS/server.py --port $PANEL_CAM_PORT --out $C > $C/server.log 2>&1 &
SRV=$!
sleep 1
A reverse tcp:$PANEL_CAM_PORT tcp:$PANEL_CAM_PORT > /dev/null
A shell input keyevent KEYCODE_WAKEUP
# RESTART_CHROME=1: Chrome's camera pipeline wedged on 2026-12-21 (eighteen tabs, hung
# photographs; no app held the camera, and getUserMedia still hung). A restart clears it,
# and the open tabs with it.
# Every session: Chrome does not hand the camera from a tab that holds it to a new one
# (2026-12-21, twice), so each session starts from a Chrome that holds nothing.
[ -z "${KEEP_CHROME:-}" ] && { A shell am force-stop com.android.chrome; sleep 2; }
# The page, opened fresh now that the server is up: a tab opened before it was says
# "refused to connect" and never recovers (2026-12-21: fifteen of them). The camera
# passes to the new tab; the old ones keep nothing.
A shell am start -a android.intent.action.VIEW -d http://127.0.0.1:$PANEL_CAM_PORT/ com.android.chrome > /dev/null 2>&1
grab() { curl -s -o "$3" -w '%{http_code}' --max-time "${4:-15}" -X POST "http://127.0.0.1:$PANEL_CAM_PORT/grab?kind=$1${2:-}"; }
live=0
for _ in 1 2 3 4 5 6; do
    sleep 2
    # The first frames take their time: the camera changes hands from the last tab.
    [ "$(grab video "&torch=0&zoom=${ZOOM:-2.5}&ev=${EV:--2}" "$C/torch-off-probe.jpg" 20)" = 200 ] && [ -s "$C/torch-off-probe.jpg" ] && { live=1; break; }
    adb -s "$P" exec-out screencap -p > "$C/session-start.png" 2>/dev/null
done
if [ "$live" != 1 ]; then echo "   FAIL: the camera page does not answer"; kill "$SRV"; wait "$SRV" 2>/dev/null; A reverse --remove tcp:$PANEL_CAM_PORT; exit 3; fi
"$@"; RC=$?
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?decode=off" --max-time 5
curl -s -o /dev/null -X POST "http://127.0.0.1:$PANEL_CAM_PORT/control?record=off" --max-time 5; sleep 3
kill "$SRV" 2>/dev/null; wait "$SRV" 2>/dev/null
A reverse --remove tcp:$PANEL_CAM_PORT 2>/dev/null
labgrid-client -p f469-specter-film set-comment "window closed $(date -u '+%Y-%m-%dT%H:%M:%SZ'): $PURPOSE $(date -u '+%Y-%m-%d')" >/dev/null 2>&1
echo "== session: $PURPOSE done at $(date -u '+%H:%M:%SZ'), exit $RC"
exit $RC
