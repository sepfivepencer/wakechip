// seq_detect_moore.sv - detect the bit pattern 1011 (overlaps allowed).
//
// Moore vs Mealy (compare with seq_detect_mealy.sv):
// Moore: output depends only on the state. Needs an extra "found" state and
//        the output appears one cycle AFTER the last 1 is sampled.
// Mealy: output depends on state AND input. Fewer states, and the output is
//        high in the SAME cycle the last 1 is on the input.
module seq_detect_moore (
    input  logic clk,
    input  logic rst_n,
    input  logic din,
    output logic hit
);
  typedef enum logic [2:0] {S0, S1, S10, S101, S1011} state_e;
  state_e state, next;

  always_comb begin
    unique case (state)
      S0:      next = din ? S1    : S0;
      S1:      next = din ? S1    : S10;
      S10:     next = din ? S101  : S0;
      S101:    next = din ? S1011 : S10;
      S1011:   next = din ? S1    : S10;  // overlap: the last "1" restarts
      // verilator coverage_off
      default: next = S0;
      // verilator coverage_on
    endcase
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) state <= S0;
    else state <= next;
  end

  assign hit = (state == S1011);
endmodule
