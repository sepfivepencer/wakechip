# Stage 5 concepts, in plain English

All area, timing and power numbers in this stage are **tool estimates** from
open-source tools (Yosys, OpenROAD/OpenSTA inside OpenLane, sky130 standard
cells). They are not measurements of a real chip.

## 1. Synthesis: RTL -> gates

Yosys reads the SystemVerilog and turns it into a netlist of simple gates and
flip-flops. Two flavours here:
- `make area` (`scripts/yosys_area.py`): *generic* gates (`$_AND_`, `$_DFF_`...).
  Good for comparing designs against each other ("Booth is smaller than the
  array multiplier"), but a generic gate has no real size or delay.
- OpenLane: maps to the **sky130_fd_sc_hd** library, real cells with a real
  area in um^2 and a delay table for every input slope and output load.

## 2. Place and route (PnR)

The netlist is a list of cells and wires, with no positions. OpenLane:
1. **Floorplan**: picks a die size (`FP_CORE_UTIL` = how full the core area
   is), power rings and stripes.
2. **Placement**: puts every cell on a row, trying to keep connected cells close.
3. **Clock tree synthesis (CTS)**: builds a buffer tree so the clock edge
   reaches all ~2000 flip-flops at nearly the same time.
4. **Routing**: draws the metal wires on 5 metal layers.
5. **Signoff**: extracts the real wire resistance and capacitance (RC),
   reruns timing, checks the layout rules (DRC) and that the layout matches the
   netlist (LVS).

The result is a GDS file, the "photo mask" picture in the README.

## 3. Static timing analysis (STA)

STA doesn't simulate. For every path from one flip-flop to the next it adds
up the cell delays and wire delays, then checks:

    clock period >= clock-to-Q + logic delay + wire delay + setup time

**slack** = period - (path delay). Positive slack: the path fits. Negative:
the chip would compute garbage at that clock. The slowest path is the
**critical path**, and

    fmax ~= 1 / (period - worst slack)

## 4. Corners

Transistors are faster or slower depending on the factory (process), the
voltage and the temperature (PVT). sky130 gives three libraries:
- **typical** (tt, 1.80 V, 25 C)
- **slowest** (ss, 1.60 V, 100 C): the one a real product must meet
- **fastest** (ff, 1.95 V, -40 C): used to check hold time (paths too fast)

Wires also vary (rcx_min / nom / max). We report all three cell corners at
nominal wires. One design has a different fmax at each corner, so we always
say which corner a number is from.

## 5. Finding and fixing one critical path

The baseline run reported its worst path as

    rd_m[0] (EX/MEM destination register)
      -> forwarding compare (rd_m == rs1_e ?)
      -> forwarding mux (pick the operand)
      -> 33x33 multiplier
      -> u_md.prod[63] (product register)

The forwarding logic and the whole multiplier sit in one clock cycle. The fix
is **pipelining**: put a register between them (`muldiv.sv`, `sa_q`/`sb_q`).
Now cycle 1 is "forward and latch operands", cycle 2 is "multiply". The cost
is one more cycle per MUL, which the pipeline already handles because the
multiply unit has a busy/done handshake. Whether the trade is worth it is
answered by **time = cycles / fmax**, not by either number alone.

## 6. Power estimate

    P = P_dynamic + P_leakage,   P_dynamic ~= a * C * V^2 * f

- **switching**: charging the wire and gate capacitance (C) each time a
  signal flips; `a` is how often it flips (activity).
- **internal**: short-circuit current inside each cell when it switches.
- **leakage**: current that leaks even when nothing switches.

OpenSTA doesn't know our program, so it uses a **default activity** guess on
every input. The number tells you the order of magnitude and lets you compare
two versions of the same design; it is not what a real chip running the KWS
program would draw. A better estimate needs a VCD from simulation (a
possible next step).
