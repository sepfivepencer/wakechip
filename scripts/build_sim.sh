#!/usr/bin/env bash
# Build the Verilator SoC testbench for one core.
# *-mul1 variants use the 1-cycle multiplier from before the Stage 5 timing fix.
set -euo pipefail
core=${1:?usage: build_sim.sh single|pipe|pipe-booth|soc|pipe-mul1|soc-mul1}
cd "$(dirname "$0")/.."
case "$core" in
  single) def="" ;;
  pipe) def="-DCORE_PIPE" ;;
  pipe-booth) def="-DCORE_PIPE -DBOOTH_MUL" ;;
  soc) def="-DSOC" ;;
  pipe-mul1) def="-DCORE_PIPE -DWAKECHIP_MUL_ONE_STAGE" ;;
  soc-mul1) def="-DSOC -DWAKECHIP_MUL_ONE_STAGE" ;;
  *) echo "unknown core $core"; exit 1 ;;
esac
verilator --binary --timing -j 4 -O3 -Wall -Wno-fatal -Wno-UNUSEDSIGNAL \
  -Wno-PROCASSINIT -Wno-SYNCASYNCNET $def --top-module tb_soc \
  -Mdir "build/sim_$core" -o Vtb_soc \
  -f rtl/files.f -f rtl/core.f -f rtl/npu.f -f rtl/soc_top.f -f rtl/soc.f sim/tb_soc.sv >/dev/null
echo "built build/sim_$core/Vtb_soc"
