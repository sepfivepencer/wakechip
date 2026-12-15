// wakechip_pkg.sv - shared constants for WakeChip.
// ALU op codes are {funct7[5], funct3} from the RISC-V R-type encoding,
// so the Stage 2 decoder can pass instruction bits straight through.
//
// We use plain 4-bit constants instead of an enum type on the port: Yosys
// (which we use for synthesis) does not accept package types in port lists.
package wakechip_pkg;

  localparam logic [3:0] ALU_ADD  = 4'b0_000;
  localparam logic [3:0] ALU_SLL  = 4'b0_001;
  localparam logic [3:0] ALU_SLT  = 4'b0_010;
  localparam logic [3:0] ALU_SLTU = 4'b0_011;
  localparam logic [3:0] ALU_XOR  = 4'b0_100;
  localparam logic [3:0] ALU_SRL  = 4'b0_101;
  localparam logic [3:0] ALU_OR   = 4'b0_110;
  localparam logic [3:0] ALU_AND  = 4'b0_111;
  localparam logic [3:0] ALU_SUB  = 4'b1_000;
  localparam logic [3:0] ALU_SRA  = 4'b1_101;

endpackage
