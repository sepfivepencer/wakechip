// decoder.sv - RV32IM instruction decoder + immediate generator.
// Pure combinational: one instruction in, control signals out. Both the
// single-cycle and the pipelined core use it.
module decoder #(
    parameter bit EN_M = 1'b1  // decode the M extension (mul/div)
) (
    input  logic [31:0] instr,
    output logic [ 4:0] rs1,
    output logic [ 4:0] rs2,
    output logic [ 4:0] rd,
    output logic [31:0] imm,
    output logic        uses_rs1,   // for hazard detection
    output logic        uses_rs2,
    output logic [ 3:0] alu_op,     // wakechip_pkg::ALU_*
    output logic [ 1:0] a_sel,      // rv_pkg::A_*
    output logic        b_imm,      // ALU operand B = imm (else rs2)
    output logic [ 1:0] res_sel,    // rv_pkg::R_*
    output logic        reg_we,
    output logic        mem_re,
    output logic        mem_we,
    output logic [ 1:0] mem_size,
    output logic        mem_uns,    // LBU/LHU
    output logic        branch,
    output logic [ 2:0] br_f3,
    output logic        jal,
    output logic        jalr,
    output logic        is_md,      // M-extension instruction
    output logic [ 2:0] md_op,      // funct3: MUL..REMU
    output logic [11:0] csr,
    output logic        halt,       // ECALL / EBREAK: end of simulation
    output logic        illegal
);
  logic [6:0] opc, f7;
  logic [2:0] f3;
  assign opc = instr[6:0];
  assign f3  = instr[14:12];
  assign f7  = instr[31:25];
  assign rs1 = instr[19:15];
  assign rs2 = instr[24:20];
  assign rd  = instr[11:7];
  assign csr = instr[31:20];
  assign br_f3 = f3;
  assign md_op = f3;
  assign mem_size = f3[1:0];
  assign mem_uns  = f3[2];

  // Immediate formats
  logic [31:0] imm_i, imm_s, imm_b, imm_u, imm_j;
  assign imm_i = {{20{instr[31]}}, instr[31:20]};
  assign imm_s = {{20{instr[31]}}, instr[31:25], instr[11:7]};
  assign imm_b = {{19{instr[31]}}, instr[31], instr[7], instr[30:25], instr[11:8], 1'b0};
  assign imm_u = {instr[31:12], 12'b0};
  assign imm_j = {{11{instr[31]}}, instr[31], instr[19:12], instr[20], instr[30:21], 1'b0};

  always_comb begin
    imm = imm_i;
    uses_rs1 = 1'b0;
    uses_rs2 = 1'b0;
    alu_op = wakechip_pkg::ALU_ADD;
    a_sel = rv_pkg::A_RS1;
    b_imm = 1'b0;
    res_sel = rv_pkg::R_ALU;
    reg_we = 1'b0;
    mem_re = 1'b0;
    mem_we = 1'b0;
    branch = 1'b0;
    jal = 1'b0;
    jalr = 1'b0;
    is_md = 1'b0;
    halt = 1'b0;
    illegal = 1'b0;

    unique case (opc)
      rv_pkg::OP_LUI: begin
        imm = imm_u; a_sel = rv_pkg::A_ZERO; b_imm = 1'b1; reg_we = 1'b1;
      end
      rv_pkg::OP_AUIPC: begin
        imm = imm_u; a_sel = rv_pkg::A_PC; b_imm = 1'b1; reg_we = 1'b1;
      end
      rv_pkg::OP_JAL: begin
        imm = imm_j; jal = 1'b1; res_sel = rv_pkg::R_PC4; reg_we = 1'b1;
      end
      rv_pkg::OP_JALR: begin
        imm = imm_i; jalr = 1'b1; uses_rs1 = 1'b1; b_imm = 1'b1; res_sel = rv_pkg::R_PC4; reg_we = 1'b1;
        illegal = (f3 != 3'b000);
      end
      rv_pkg::OP_BRANCH: begin
        imm = imm_b; branch = 1'b1; uses_rs1 = 1'b1; uses_rs2 = 1'b1;
        illegal = (f3 == 3'b010) || (f3 == 3'b011);
      end
      rv_pkg::OP_LOAD: begin
        imm = imm_i; uses_rs1 = 1'b1; b_imm = 1'b1; mem_re = 1'b1; reg_we = 1'b1;
        illegal = (f3 == 3'b011) || (f3[2:1] == 2'b11);
      end
      rv_pkg::OP_STORE: begin
        imm = imm_s; uses_rs1 = 1'b1; uses_rs2 = 1'b1; b_imm = 1'b1; mem_we = 1'b1;
        illegal = (f3[2] == 1'b1) || (f3[1:0] == 2'b11);
      end
      rv_pkg::OP_IMM: begin
        imm = imm_i; uses_rs1 = 1'b1; b_imm = 1'b1; reg_we = 1'b1;
        // Only SRAI uses instr[30] as part of the opcode.
        alu_op = {(f3 == 3'b101) & instr[30], f3};
      end
      rv_pkg::OP_OP: begin
        uses_rs1 = 1'b1; uses_rs2 = 1'b1; reg_we = 1'b1;
        if (f7 == 7'b0000001) begin
          is_md = 1'b1;
          illegal = !EN_M;
        end else begin
          alu_op = {instr[30], f3};
          illegal = !((f7 == 7'b0) || (f7 == 7'b0100000 && (f3 == 3'b000 || f3 == 3'b101)));
        end
      end
      rv_pkg::OP_FENCE: ;  // FENCE / FENCE.I: no caches, so a no-op
      rv_pkg::OP_SYSTEM: begin
        if (f3 == 3'b000) halt = 1'b1;  // ECALL / EBREAK
        else if (f3 == 3'b010 && rs1 == 5'd0) begin  // CSRRS rd, csr, x0 = CSRR
          res_sel = rv_pkg::R_CSR; reg_we = 1'b1;
        end else illegal = 1'b1;
      end
      // verilator coverage_off
      default: illegal = 1'b1;
      // verilator coverage_on
    endcase
  end
endmodule
