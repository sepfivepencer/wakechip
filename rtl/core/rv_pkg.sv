// rv_pkg.sv - RISC-V encodings and core control constants.
// Plain localparams (no enum/struct types on ports) so Yosys accepts them.
package rv_pkg;
  // Major opcodes (instr[6:0])
  localparam logic [6:0] OP_LUI    = 7'b0110111;
  localparam logic [6:0] OP_AUIPC  = 7'b0010111;
  localparam logic [6:0] OP_JAL    = 7'b1101111;
  localparam logic [6:0] OP_JALR   = 7'b1100111;
  localparam logic [6:0] OP_BRANCH = 7'b1100011;
  localparam logic [6:0] OP_LOAD   = 7'b0000011;
  localparam logic [6:0] OP_STORE  = 7'b0100011;
  localparam logic [6:0] OP_IMM    = 7'b0010011;
  localparam logic [6:0] OP_OP     = 7'b0110011;
  localparam logic [6:0] OP_FENCE  = 7'b0001111;
  localparam logic [6:0] OP_SYSTEM = 7'b1110011;

  // ALU operand A select
  localparam logic [1:0] A_RS1  = 2'd0;
  localparam logic [1:0] A_PC   = 2'd1;
  localparam logic [1:0] A_ZERO = 2'd2;

  // Result select (what the instruction writes back, apart from loads)
  localparam logic [1:0] R_ALU = 2'd0;  // ALU (or mul/div in the pipeline)
  localparam logic [1:0] R_PC4 = 2'd1;  // JAL/JALR link address
  localparam logic [1:0] R_CSR = 2'd2;  // cycle / instret counters

  // Load/store size = funct3[1:0]
  localparam logic [1:0] SZ_B = 2'd0;
  localparam logic [1:0] SZ_H = 2'd1;
  /* verilator lint_off UNUSEDPARAM */
  localparam logic [1:0] SZ_W = 2'd2;  // handled by the default case
  /* verilator lint_on UNUSEDPARAM */

  // Read-only counter CSRs (Zicntr)
  localparam logic [11:0] CSR_CYCLE    = 12'hC00;
  localparam logic [11:0] CSR_INSTRET  = 12'hC02;
  localparam logic [11:0] CSR_CYCLEH   = 12'hC80;
  localparam logic [11:0] CSR_INSTRETH = 12'hC82;
  localparam logic [11:0] CSR_MCYCLE   = 12'hB00;
  localparam logic [11:0] CSR_MINSTRET = 12'hB02;
endpackage
