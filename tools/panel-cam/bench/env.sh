# Sourced by every bench script: where things are. Override with the environment.
#   PANEL_CAM_OUT   photographs, logs, recordings, the rig file   (default /tmp/panel-cam)
#   PANEL_CAM_ELFS  the examples' ELFs, by name: cargo build --release --target thumbv7em-none-eabihf --examples
#   PANEL_CAM_PROBE the probe-rs probe selector; PANEL_CAM_PHONE the phone's adb serial
# Everything here runs under the bench lock and a signed hold, as AGENTS.md and
# docs/labgrid.md say: `bench_take.py -p f469-specter-film --as "<name>~est=<dur>~<purpose>" -- bash <script>`.
HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
TOOLS=$(dirname "$HERE")
REPO=$(dirname "$(dirname "$TOOLS")")
export PANEL_CAM_OUT=${PANEL_CAM_OUT:-/tmp/panel-cam}
export PANEL_CAM_ELFS=${PANEL_CAM_ELFS:-$REPO/target/thumbv7em-none-eabihf/release/examples}
export PANEL_CAM_PROBE=${PANEL_CAM_PROBE:-0483:374b:066FFF505567494867224125}
export PANEL_CAM_PHONE=${PANEL_CAM_PHONE:-RF8NB01ZYAH}
export PANEL_CAM_PORT=${PANEL_CAM_PORT:-8765}
mkdir -p "$PANEL_CAM_OUT"
