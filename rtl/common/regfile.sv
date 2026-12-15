// regfile.sv - RISC-V integer register file: 32 x 32-bit,
// two combinational read ports, one synchronous write port.
// x0 always reads as zero and writes to it are ignored.
// A read of the register being written in the same cycle returns the OLD
// value (no internal bypass). The Stage 2 pipeline handles that with
// forwarding, so we keep this block simple and explicit.
module regfile (
    input  logic        clk,
    input  logic [ 4:0] raddr1,
    output logic [31:0] rdata1,
    input  logic [ 4:0] raddr2,
    output logic [31:0] rdata2,
    input  logic        we,
    input  logic [ 4:0] waddr,
    input  logic [31:0] wdata
);
  // There is no storage for x0: the read muxes below return 0 for it.
  logic [31:0] regs[1:31];

  always_ff @(posedge clk) begin
    if (we && waddr != 5'd0) regs[waddr] <= wdata;
  end

  assign rdata1 = (raddr1 == 5'd0) ? 32'b0 : regs[raddr1];
  assign rdata2 = (raddr2 == 5'd0) ? 32'b0 : regs[raddr2];
endmodule
