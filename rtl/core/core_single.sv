// core_single.sv - single-cycle RV32I core.
//
// Every instruction is fetched, decoded, executed, and written back in ONE
// clock cycle. Simple to reason about: the PC register and the register file
// are the only state. The clock period must cover the slowest instruction
// (a load: fetch + decode + regfile + ALU + data memory + writeback), which is
// why real cores pipeline (see core_pipe.sv).
//
// Memories have combinational reads (like a tightly coupled SRAM read in the
// same cycle). No M extension here: mul/div is multi-cycle, so it lives in
// the pipelined core.
module core_single #(
    parameter logic [31:0] RESET_PC = 32'h0
) (
    input  logic        clk,
    input  logic        rst_n,
    // instruction memory
    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,
    // data memory
    output logic [31:0] dmem_addr,
    output logic        dmem_re,
    output logic        dmem_we,
    output logic [ 3:0] dmem_wstrb,
    output logic [31:0] dmem_wdata,
    input  logic [31:0] dmem_rdata,
    // status
    output logic        retire,    // one instruction completed this cycle
    output logic        halt,      // ECALL/EBREAK executed
    output logic        illegal
);
  logic [31:0] pc, pc4, instr;
  logic [63:0] cycle_cnt, instret_cnt;

  assign imem_addr = pc;
  assign instr = imem_rdata;
  assign pc4 = pc + 32'd4;

  // ---- decode ----
  logic [4:0] rs1, rs2, rd;
  logic [31:0] imm;
  logic uses_rs1, uses_rs2, b_imm, reg_we, mem_re, mem_we, mem_uns;
  logic branch, jal, jalr, is_md, halt_d, illegal_d;
  logic [3:0] alu_op;
  logic [1:0] a_sel, res_sel, mem_size;
  logic [2:0] br_f3, md_op;
  logic [11:0] csr;

  decoder #(.EN_M(1'b0)) u_dec (
      .instr, .rs1, .rs2, .rd, .imm, .uses_rs1, .uses_rs2, .alu_op, .a_sel,
      .b_imm, .res_sel, .reg_we, .mem_re, .mem_we, .mem_size, .mem_uns,
      .branch, .br_f3, .jal, .jalr, .is_md, .md_op, .csr,
      .halt(halt_d), .illegal(illegal_d)
  );

  // ---- register file ----
  logic [31:0] rv1, rv2, wb_data;
  regfile u_rf (
      .clk, .raddr1(rs1), .rdata1(rv1), .raddr2(rs2), .rdata2(rv2),
      .we(reg_we && rst_n), .waddr(rd), .wdata(wb_data)
  );

  // ---- execute ----
  logic [31:0] alu_a, alu_b, alu_y;
  logic alu_zero, br_taken;
  always_comb begin
    unique case (a_sel)
      rv_pkg::A_PC:   alu_a = pc;
      rv_pkg::A_ZERO: alu_a = 32'd0;
      default:        alu_a = rv1;
    endcase
  end
  assign alu_b = b_imm ? imm : rv2;
  alu u_alu (.a(alu_a), .b(alu_b), .op(alu_op), .y(alu_y), .zero(alu_zero));
  branch_unit u_br (.a(rv1), .b(rv2), .f3(br_f3), .taken(br_taken));

  // ---- memory ----
  logic [31:0] load_val;
  assign dmem_addr = alu_y;
  assign dmem_re = mem_re;
  assign dmem_we = mem_we && rst_n;
  store_align u_st (.addr_lo(alu_y[1:0]), .size(mem_size), .data(rv2),
                    .wdata(dmem_wdata), .wstrb(dmem_wstrb));
  load_align u_ld (.addr_lo(alu_y[1:0]), .size(mem_size), .uns(mem_uns),
                   .rdata(dmem_rdata), .value(load_val));

  // ---- counters (read with rdcycle / rdinstret) ----
  logic [31:0] csr_val;
  always_comb begin
    unique case (csr)
      rv_pkg::CSR_CYCLE, rv_pkg::CSR_MCYCLE:     csr_val = cycle_cnt[31:0];
      rv_pkg::CSR_CYCLEH:                        csr_val = cycle_cnt[63:32];
      rv_pkg::CSR_INSTRET, rv_pkg::CSR_MINSTRET: csr_val = instret_cnt[31:0];
      rv_pkg::CSR_INSTRETH:                      csr_val = instret_cnt[63:32];
      default:                                   csr_val = 32'd0;
    endcase
  end

  // ---- write back ----
  always_comb begin
    if (mem_re) wb_data = load_val;
    else begin
      unique case (res_sel)
        rv_pkg::R_PC4: wb_data = pc4;
        rv_pkg::R_CSR: wb_data = csr_val;
        default:       wb_data = alu_y;
      endcase
    end
  end

  // ---- next PC ----
  logic [31:0] next_pc;
  always_comb begin
    if (jal || (branch && br_taken)) next_pc = pc + imm;
    else if (jalr) next_pc = alu_y & ~32'd1;  // alu_y = rs1 + imm
    else next_pc = pc4;
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pc <= RESET_PC;
      cycle_cnt <= '0;
      instret_cnt <= '0;
    end else begin
      cycle_cnt <= cycle_cnt + 64'd1;
      if (!halt_d) begin
        pc <= next_pc;
        instret_cnt <= instret_cnt + 64'd1;
      end
    end
  end

  assign retire  = rst_n && !halt_d;
  assign halt    = halt_d;
  assign illegal = illegal_d;

  // Unused decoder outputs in this core.
  logic unused;
  assign unused = ^{uses_rs1, uses_rs2, is_md, md_op, alu_zero};
endmodule
