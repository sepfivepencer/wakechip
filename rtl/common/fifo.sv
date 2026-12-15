// fifo.sv - synchronous FIFO, first-word-fall-through.
//
// Read and write pointers have one extra bit beyond what is needed to index
// DEPTH entries. If all bits match, the FIFO is empty. If only the extra
// (wrap) bit differs, the writer has lapped the reader: the FIFO is full.
//
// rdata always shows the oldest entry (valid when !empty); pop removes it.
// A push while full or a pop while empty is ignored (and counted as an
// overflow / underflow event so tests can see it).
module fifo #(
    parameter int WIDTH = 8,
    parameter int DEPTH = 8  // must be a power of two, >= 2
) (
    input  logic                     clk,
    input  logic                     rst_n,
    input  logic                     push,
    input  logic [        WIDTH-1:0] wdata,
    input  logic                     pop,
    output logic [        WIDTH-1:0] rdata,
    output logic                     full,
    output logic                     empty,
    output logic [$clog2(DEPTH):0]   count,
    output logic                     overflow,   // 1-cycle pulse
    output logic                     underflow   // 1-cycle pulse
);
  localparam int AW = $clog2(DEPTH);

  logic [WIDTH-1:0] mem[DEPTH];
  logic [AW:0] wptr, rptr;
  logic do_push, do_pop;

  assign empty   = (wptr == rptr);
  assign full    = (wptr[AW] != rptr[AW]) && (wptr[AW-1:0] == rptr[AW-1:0]);
  assign count   = wptr - rptr;
  assign do_push = push && !full;
  assign do_pop  = pop && !empty;
  assign rdata   = mem[rptr[AW-1:0]];

  always_ff @(posedge clk) begin
    if (do_push) mem[wptr[AW-1:0]] <= wdata;
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      wptr      <= '0;
      rptr      <= '0;
      overflow  <= 1'b0;
      underflow <= 1'b0;
    end else begin
      if (do_push) wptr <= wptr + 1'b1;
      if (do_pop) rptr <= rptr + 1'b1;
      overflow  <= push && full;
      underflow <= pop && empty;
    end
  end
endmodule
