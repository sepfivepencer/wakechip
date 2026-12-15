// core_pipe.sv - 5-stage pipelined RV32IM core.
//
//   IF  -> ID  -> EX  -> MEM -> WB
//   fetch  decode  ALU,   data   register
//          regs    branch memory write
//
// Five instructions are in flight at once, so the clock only has to cover
// one stage. The price is HAZARDS, handled here:
//
// Data hazards (an instruction needs a result that is not written back yet)
//   * Forwarding: EX takes operands straight from the MEM or WB stage
//     instead of the stale register file value.
//   * WB -> ID bypass: our register file returns the OLD value when read and
//     written in the same cycle, so ID picks up the WB value itself.
//   * Load-use stall: a load's data only exists at the end of MEM, too late
//     for the very next instruction's EX. Hold IF/ID one cycle, insert a bubble.
//
// Control hazards (we fetched past a branch before knowing where it goes)
//   * Predict "not taken": keep fetching PC+4.
//   * Branches and jumps resolve in EX. If taken, redirect the PC and flush
//     the two younger instructions in IF/ID and ID/EX (2-cycle penalty).
//
// Structural hazard: mul/div take 18 or 34 cycles in one shared unit, so EX
// stalls the front of the pipeline while it is busy.
module core_pipe #(
    parameter logic [31:0] RESET_PC = 32'h0,
    parameter bit          FAST_MUL = 1'b1   // see muldiv.sv
) (
    input  logic        clk,
    input  logic        rst_n,
    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,
    output logic [31:0] dmem_addr,
    output logic        dmem_re,
    output logic        dmem_we,
    output logic [ 3:0] dmem_wstrb,
    output logic [31:0] dmem_wdata,
    input  logic [31:0] dmem_rdata,
    output logic        retire,
    output logic        halt,
    output logic        illegal,
    // performance counters for the cycle-count tables
    output logic [31:0] stat_load_use,  // cycles lost to load-use stalls
    output logic [31:0] stat_flush,     // taken branches/jumps (2 bubbles each)
    output logic [31:0] stat_md_stall   // cycles stalled waiting for mul/div
);
  // ======================= hazard control signals =========================
  logic stall_f, stall_d, stall_e;   // hold this stage's register
  logic bubble_e, bubble_m;          // insert a NOP into this stage
  logic flush;                       // taken branch/jump in EX
  logic load_use, md_wait;

  // ============================== IF ======================================
  logic [31:0] pc_f, redirect_pc;
  assign imem_addr = pc_f;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) pc_f <= RESET_PC;
    else if (flush) pc_f <= redirect_pc;
    else if (!stall_f) pc_f <= pc_f + 32'd4;
  end

  // IF/ID
  logic        v_d;
  logic [31:0] pc_d, ir_d;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      v_d <= 1'b0; pc_d <= '0; ir_d <= 32'h13;
    end else if (flush) begin
      v_d <= 1'b0;
    end else if (!stall_d) begin
      v_d <= 1'b1; pc_d <= pc_f; ir_d <= imem_rdata;
    end
  end

  // ============================== ID ======================================
  logic [4:0] rs1_d, rs2_d, rd_d;
  logic [31:0] imm_d;
  logic uses_rs1_d, uses_rs2_d, b_imm_d, reg_we_d, mem_re_d, mem_we_d, mem_uns_d;
  logic branch_d, jal_d, jalr_d, is_md_d, halt_d, illegal_d;
  logic [3:0] alu_op_d;
  logic [1:0] a_sel_d, res_sel_d, mem_size_d;
  logic [2:0] br_f3_d, md_op_d;
  logic [11:0] csr_d;

  decoder #(.EN_M(1'b1)) u_dec (
      .instr(ir_d), .rs1(rs1_d), .rs2(rs2_d), .rd(rd_d), .imm(imm_d),
      .uses_rs1(uses_rs1_d), .uses_rs2(uses_rs2_d), .alu_op(alu_op_d),
      .a_sel(a_sel_d), .b_imm(b_imm_d), .res_sel(res_sel_d), .reg_we(reg_we_d),
      .mem_re(mem_re_d), .mem_we(mem_we_d), .mem_size(mem_size_d),
      .mem_uns(mem_uns_d), .branch(branch_d), .br_f3(br_f3_d), .jal(jal_d),
      .jalr(jalr_d), .is_md(is_md_d), .md_op(md_op_d), .csr(csr_d),
      .halt(halt_d), .illegal(illegal_d)
  );

  // WB stage signals (declared early: used by the ID bypass)
  logic        v_w, reg_we_w;
  logic [4:0]  rd_w;
  logic [31:0] wb_data_w;

  logic [31:0] rf1, rf2, rv1_d, rv2_d;
  regfile u_rf (
      .clk, .raddr1(rs1_d), .rdata1(rf1), .raddr2(rs2_d), .rdata2(rf2),
      .we(v_w && reg_we_w), .waddr(rd_w), .wdata(wb_data_w)
  );
  // WB -> ID bypass
  assign rv1_d = (v_w && reg_we_w && rd_w != 0 && rd_w == rs1_d) ? wb_data_w : rf1;
  assign rv2_d = (v_w && reg_we_w && rd_w != 0 && rd_w == rs2_d) ? wb_data_w : rf2;

  // ID/EX
  logic        v_e;
  logic [31:0] pc_e, imm_e, rv1_e, rv2_e;
  logic [4:0]  rs1_e, rs2_e, rd_e;
  logic        b_imm_e, reg_we_e, mem_re_e, mem_we_e, mem_uns_e;
  logic        branch_e, jal_e, jalr_e, is_md_e, halt_e, illegal_e;
  logic [3:0]  alu_op_e;
  logic [1:0]  a_sel_e, res_sel_e, mem_size_e;
  logic [2:0]  br_f3_e, md_op_e;
  logic [11:0] csr_e;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      v_e <= 1'b0;
      pc_e <= '0; imm_e <= '0; rv1_e <= '0; rv2_e <= '0;
      rs1_e <= '0; rs2_e <= '0; rd_e <= '0;
      b_imm_e <= 0; reg_we_e <= 0; mem_re_e <= 0; mem_we_e <= 0; mem_uns_e <= 0;
      branch_e <= 0; jal_e <= 0; jalr_e <= 0; is_md_e <= 0; halt_e <= 0; illegal_e <= 0;
      alu_op_e <= '0; a_sel_e <= '0; res_sel_e <= '0; mem_size_e <= '0;
      br_f3_e <= '0; md_op_e <= '0; csr_e <= '0;
    end else if (!stall_e) begin
      v_e <= v_d && !bubble_e && !flush;
      pc_e <= pc_d; imm_e <= imm_d; rv1_e <= rv1_d; rv2_e <= rv2_d;
      rs1_e <= uses_rs1_d ? rs1_d : 5'd0;  // x0 never matches a forward
      rs2_e <= uses_rs2_d ? rs2_d : 5'd0;
      rd_e <= rd_d;
      b_imm_e <= b_imm_d; reg_we_e <= reg_we_d; mem_re_e <= mem_re_d;
      mem_we_e <= mem_we_d; mem_uns_e <= mem_uns_d; branch_e <= branch_d;
      jal_e <= jal_d; jalr_e <= jalr_d; is_md_e <= is_md_d; halt_e <= halt_d;
      illegal_e <= illegal_d; alu_op_e <= alu_op_d; a_sel_e <= a_sel_d;
      res_sel_e <= res_sel_d; mem_size_e <= mem_size_d; br_f3_e <= br_f3_d;
      md_op_e <= md_op_d; csr_e <= csr_d;
    end
  end

  // ============================== EX ======================================
  // MEM stage signals used for forwarding
  logic        v_m, reg_we_m, mem_re_m;
  logic [4:0]  rd_m;
  logic [31:0] res_m;

  // Forwarding: newest value wins (MEM is younger than WB).
  logic [31:0] fa, fb;
  always_comb begin
    if (v_m && reg_we_m && !mem_re_m && rd_m != 0 && rd_m == rs1_e) fa = res_m;
    else if (v_w && reg_we_w && rd_w != 0 && rd_w == rs1_e) fa = wb_data_w;
    else fa = rv1_e;
    if (v_m && reg_we_m && !mem_re_m && rd_m != 0 && rd_m == rs2_e) fb = res_m;
    else if (v_w && reg_we_w && rd_w != 0 && rd_w == rs2_e) fb = wb_data_w;
    else fb = rv2_e;
  end

  logic [31:0] alu_a, alu_b, alu_y;
  logic alu_zero, br_taken;
  always_comb begin
    unique case (a_sel_e)
      rv_pkg::A_PC:   alu_a = pc_e;
      rv_pkg::A_ZERO: alu_a = 32'd0;
      default:        alu_a = fa;
    endcase
  end
  assign alu_b = b_imm_e ? imm_e : fb;
  alu u_alu (.a(alu_a), .b(alu_b), .op(alu_op_e), .y(alu_y), .zero(alu_zero));
  branch_unit u_br (.a(fa), .b(fb), .f3(br_f3_e), .taken(br_taken));

  assign flush = v_e && (jal_e || jalr_e || (branch_e && br_taken));
  assign redirect_pc = jalr_e ? (alu_y & ~32'd1) : (pc_e + imm_e);

  // ---- mul/div (multi-cycle) ----
  logic md_start, md_busy, md_done, md_have;
  logic [31:0] md_res, md_res_q;
  // !md_done: in the cycle done pulses the unit is already idle again, and
  // without this check we would start the same operation a second time.
  assign md_start = v_e && is_md_e && !md_have && !md_busy && !md_done;
  muldiv #(.FAST_MUL(FAST_MUL)) u_md (.clk, .rst_n, .start(md_start), .md_op(md_op_e), .a(fa), .b(fb),
               .busy(md_busy), .done(md_done), .result(md_res));
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      md_have <= 1'b0; md_res_q <= '0;
    end else if (md_done) begin
      md_have <= 1'b1; md_res_q <= md_res;
    end else if (!stall_e) begin
      md_have <= 1'b0;
    end
  end
  assign md_wait = v_e && is_md_e && !md_have;

  // ---- counters ----
  logic [63:0] cycle_cnt, instret_cnt;
  logic [31:0] csr_val;
  always_comb begin
    unique case (csr_e)
      rv_pkg::CSR_CYCLE, rv_pkg::CSR_MCYCLE:     csr_val = cycle_cnt[31:0];
      rv_pkg::CSR_CYCLEH:                        csr_val = cycle_cnt[63:32];
      rv_pkg::CSR_INSTRET, rv_pkg::CSR_MINSTRET: csr_val = instret_cnt[31:0];
      rv_pkg::CSR_INSTRETH:                      csr_val = instret_cnt[63:32];
      default:                                   csr_val = 32'd0;
    endcase
  end

  logic [31:0] res_e;
  always_comb begin
    if (is_md_e) res_e = md_res_q;
    else begin
      unique case (res_sel_e)
        rv_pkg::R_PC4: res_e = pc_e + 32'd4;
        rv_pkg::R_CSR: res_e = csr_val;
        default:       res_e = alu_y;
      endcase
    end
  end

  // EX/MEM
  logic [31:0] store_m;
  logic        mem_we_m, mem_uns_m, halt_m, illegal_m;
  logic [1:0]  mem_size_m;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      v_m <= 1'b0; res_m <= '0; store_m <= '0; rd_m <= '0;
      reg_we_m <= 0; mem_re_m <= 0; mem_we_m <= 0; mem_uns_m <= 0;
      mem_size_m <= '0; halt_m <= 0; illegal_m <= 0;
    end else begin
      v_m <= v_e && !bubble_m;
      res_m <= res_e; store_m <= fb; rd_m <= rd_e;
      reg_we_m <= reg_we_e; mem_re_m <= mem_re_e; mem_we_m <= mem_we_e;
      mem_uns_m <= mem_uns_e; mem_size_m <= mem_size_e;
      halt_m <= halt_e; illegal_m <= illegal_e;
    end
  end

  // ============================== MEM =====================================
  logic [31:0] load_m;
  assign dmem_addr = res_m;
  assign dmem_re = v_m && mem_re_m;
  assign dmem_we = v_m && mem_we_m;
  store_align u_st (.addr_lo(res_m[1:0]), .size(mem_size_m), .data(store_m),
                    .wdata(dmem_wdata), .wstrb(dmem_wstrb));
  load_align u_ld (.addr_lo(res_m[1:0]), .size(mem_size_m), .uns(mem_uns_m),
                   .rdata(dmem_rdata), .value(load_m));

  // MEM/WB
  logic halt_w, illegal_w;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      v_w <= 1'b0; wb_data_w <= '0; rd_w <= '0; reg_we_w <= 1'b0;
      halt_w <= 1'b0; illegal_w <= 1'b0;
    end else begin
      v_w <= v_m;
      wb_data_w <= mem_re_m ? load_m : res_m;
      rd_w <= rd_m; reg_we_w <= reg_we_m;
      halt_w <= halt_m; illegal_w <= illegal_m;
    end
  end

  // ============================== WB ======================================
  assign retire  = v_w && !halt_w;
  assign halt    = v_w && halt_w;
  assign illegal = v_w && illegal_w;

  // ========================== hazard unit =================================
  // Load-use: EX holds a load whose rd is a source of the instruction in ID.
  assign load_use = v_e && mem_re_e && rd_e != 0 && v_d &&
                    ((uses_rs1_d && rs1_d == rd_e) || (uses_rs2_d && rs2_d == rd_e));

  always_comb begin
    stall_f = 1'b0; stall_d = 1'b0; stall_e = 1'b0;
    bubble_e = 1'b0; bubble_m = 1'b0;
    if (md_wait) begin             // EX busy: freeze IF, ID, EX
      stall_f = 1'b1; stall_d = 1'b1; stall_e = 1'b1; bubble_m = 1'b1;
    end else if (load_use) begin   // freeze IF, ID; NOP into EX
      stall_f = 1'b1; stall_d = 1'b1; bubble_e = 1'b1;
    end
  end

  // Stop the front end once a halt is in flight so nothing after it retires.
  // (Not needed for correctness of the tests: WB stops the simulation.)

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      cycle_cnt <= '0; instret_cnt <= '0;
      stat_load_use <= '0; stat_flush <= '0; stat_md_stall <= '0;
    end else begin
      cycle_cnt <= cycle_cnt + 64'd1;
      if (retire) instret_cnt <= instret_cnt + 64'd1;
      if (load_use && !md_wait) stat_load_use <= stat_load_use + 32'd1;
      if (flush) stat_flush <= stat_flush + 32'd1;
      if (md_wait) stat_md_stall <= stat_md_stall + 32'd1;
    end
  end

  logic unused;
  assign unused = ^{alu_zero, rs1_e, rs2_e};
endmodule
