#!/usr/bin/env bash
# Run the OpenLane (v1) RTL-to-GDS flow for one design in asic/<design>.
#   scripts/openlane.sh core_pipe [tag]
# Needs Docker and the sky130 PDK in $PDK_ROOT (default ~/pdk), e.g.:
#   pip install volare && volare enable --pdk sky130 cd1748bb197f9b7af62a54507de6624e30363943
set -euo pipefail
design=${1:?usage: openlane.sh <design> [tag]}
tag=${2:-run}
root="$(cd "$(dirname "$0")/.." && pwd)"
PDK_ROOT=${PDK_ROOT:-$HOME/pdk}
IMAGE=${OPENLANE_IMAGE:-efabless/openlane:2024.04.22}
docker run --rm \
  -v "$root:/wakechip" -v "$PDK_ROOT:$PDK_ROOT" -e PDK_ROOT="$PDK_ROOT" -e PDK=sky130A \
  -w /openlane "$IMAGE" \
  ./flow.tcl -design "/wakechip/asic/$design" -tag "$tag" -overwrite -ignore_mismatches
