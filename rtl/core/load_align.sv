// load_align.sv - load alignment (combinational).
// Memory is 32 bits wide. A byte or halfword store becomes a word write
// with byte enables; a load picks its bytes out of the word and extends.
module load_align (
    input  logic [ 1:0] addr_lo,
    input  logic [ 1:0] size,
    input  logic        uns,
    input  logic [31:0] rdata,
    output logic [31:0] value
);
  logic [7:0] b;
  logic [15:0] h;
  assign b = rdata[8*addr_lo+:8];
  assign h = addr_lo[1] ? rdata[31:16] : rdata[15:0];
  always_comb begin
    unique case (size)
      rv_pkg::SZ_B: value = uns ? {24'b0, b} : {{24{b[7]}}, b};
      rv_pkg::SZ_H: value = uns ? {16'b0, h} : {{16{h[15]}}, h};
      default:      value = rdata;
    endcase
  end
endmodule
