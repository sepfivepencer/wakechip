# Stage 5: what you learned

**Digital logic / hardware design**
- The RTL-to-GDS flow: synthesis to real sky130 cells, floorplan, placement, clock tree, routing, and signoff (DRC, LVS, extracted-RC timing).
- Static timing analysis: setup slack, the critical path, and fmax = 1 / (period - slack).
- PVT corners. One design has three fmax numbers (47 / 91 / 143 MHz for the fixed core); a real product must meet the slowest one.
- Reading a timing report to find the worst path. Ours ran from the forwarding logic through the 33x33 multiplier.
- Fixing a critical path by pipelining (registering the multiplier operands). Gain: +19% fmax (typical) for +2% cells, at the cost of one extra cycle per MUL.
- Judging a hardware change by **time = cycles / fmax**. The fix adds cycles but every program still runs faster (1.07x to 1.16x).
- Operand isolation: a big unit whose inputs don't change doesn't burn switching power.

**Tools / engineering**
- Yosys generic-gate counts help compare blocks but aren't area. Real area comes from a cell library.
- Running OpenLane in Docker with a pinned PDK version, and keeping runs reproducible from a config file.
- Power estimates with default switching activity are only comparisons. A real estimate needs activity from simulation (a VCD of the KWS program), which is a good next step.
- Every area, timing and power number from open-source tools is a **tool estimate**, and it should be labelled that way.
