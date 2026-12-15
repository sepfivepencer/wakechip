// sim_ram.sv - simulation RAM: 32-bit words, two ports (instruction fetch
// and data), combinational read, byte-enable synchronous write.
// Address bits above the RAM size are ignored (so 0x8000_0000 aliases 0x0).
// Loads its initial contents from +hex=<file> (one 32-bit word per line),
// and optionally +feat=<file> at byte address +feat_base=<hex> (default C0000).
module sim_ram #(
    parameter int AW = 20  // bytes = 2**AW (1 MiB)
) (
    input  logic        clk,
    input  logic [31:0] i_addr,
    output logic [31:0] i_rdata,
    input  logic [31:0] d_addr,
    input  logic        d_we,
    input  logic [ 3:0] d_wstrb,
    input  logic [31:0] d_wdata,
    output logic [31:0] d_rdata,
    // third port for the NPU's DMA: synchronous read (data next cycle)
    input  logic        x_req,
    input  logic        x_we,
    input  logic [31:0] x_addr,
    input  logic [31:0] x_wdata,
    output logic [31:0] x_rdata
);
  localparam int WORDS = 2 ** (AW - 2);
  logic [31:0] mem[WORDS];

  assign i_rdata = mem[i_addr[AW-1:2]];
  assign d_rdata = mem[d_addr[AW-1:2]];

  always_ff @(posedge clk) begin
    if (x_req && x_we) mem[x_addr[AW-1:2]] <= x_wdata;
    if (x_req && !x_we) x_rdata <= mem[x_addr[AW-1:2]];
    if (d_we) begin
      for (int i = 0; i < 4; i++)
        if (d_wstrb[i]) mem[d_addr[AW-1:2]][8*i+:8] <= d_wdata[8*i+:8];
    end
  end

`ifndef SYNTHESIS
  initial begin
    string hex, feat;
    int feat_base;
    for (int i = 0; i < WORDS; i++) mem[i] = 32'h0;
    if ($value$plusargs("hex=%s", hex)) $readmemh(hex, mem);
    // optional second image (e.g. audio features) at a byte address
    feat_base = 32'h000C_0000;
    if ($value$plusargs("feat_base=%h", feat_base)) ;
    if ($value$plusargs("feat=%s", feat)) $readmemh(feat, mem, feat_base / 4);
  end
`endif
endmodule
