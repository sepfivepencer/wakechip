// store_align.sv - store alignment (combinational).
// Memory is 32 bits wide. A byte or halfword store becomes a word write
// with byte enables; a load picks its bytes out of the word and extends.
module store_align (
    input  logic [ 1:0] addr_lo,
    input  logic [ 1:0] size,
    input  logic [31:0] data,
    output logic [31:0] wdata,
    output logic [ 3:0] wstrb
);
  always_comb begin
    unique case (size)
      rv_pkg::SZ_B: begin
        wdata = {4{data[7:0]}};
        wstrb = 4'b0001 << addr_lo;
      end
      rv_pkg::SZ_H: begin
        wdata = {2{data[15:0]}};
        wstrb = addr_lo[1] ? 4'b1100 : 4'b0011;
      end
      default: begin
        wdata = data;
        wstrb = 4'b1111;
      end
    endcase
  end
endmodule
