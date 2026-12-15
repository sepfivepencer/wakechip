// muldiv.sv - RV32M execution unit: the Stage 1 Booth multiplier plus the
// restoring divider, behind one start/done handshake.
//   md_op (funct3): 0 MUL, 1 MULH, 2 MULHSU, 3 MULHU, 4 DIV, 5 DIVU, 6 REM, 7 REMU
//
// FAST_MUL = 0: the Stage 1 radix-4 Booth multiplier (18 cycles, small).
// FAST_MUL = 1: a 33x33 array multiplier, 2 cycles (operands registered,
//               then multiply). Define WAKECHIP_MUL_ONE_STAGE for the
//               original 1-cycle version (slower clock, see docs/stage5). This is what
//               a "normal" RV32IM core has, so it is the fair CPU baseline
//               when we compare against the accelerator.
module muldiv #(
    parameter bit FAST_MUL = 1'b1
) (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        start,
    input  logic [ 2:0] md_op,
    input  logic [31:0] a,
    input  logic [31:0] b,
    output logic        busy,
    output logic        done,
    output logic [31:0] result
);
  logic is_div;
  assign is_div = md_op[2];

  logic        m_busy, m_done, d_busy, d_done;
  logic [63:0] prod;
  logic [31:0] quot, rem;
  logic [ 2:0] op_q;  // op of the operation in flight

  logic a_sgn, b_sgn;
  assign a_sgn = (md_op[1:0] != 2'b11);                         // MUL, MULH, MULHSU
  assign b_sgn = (md_op[1:0] == 2'b01) || (md_op[1:0] == 2'b00);  // MUL, MULH

  if (FAST_MUL) begin : g_fast
    logic signed [32:0] sa, sb;
    /* verilator lint_off UNUSEDSIGNAL */
    logic signed [65:0] full;  // top 2 bits are never needed
    /* verilator lint_on UNUSEDSIGNAL */
    assign sa = {a_sgn & a[31], a};
    assign sb = {b_sgn & b[31], b};
`ifdef WAKECHIP_MUL_ONE_STAGE
    // Original version: forwarding muxes -> 33x33 multiply -> register, all
    // in ONE cycle. Static timing analysis (Stage 5) showed this is the
    // critical path of the whole core.
    assign full = sa * sb;
    always_ff @(posedge clk or negedge rst_n) begin
      if (!rst_n) begin
        prod <= '0; m_done <= 1'b0;
      end else begin
        m_done <= start && !is_div;
        if (start && !is_div) prod <= full[63:0];
      end
    end
    assign m_busy = 1'b0;
`else
    // Critical-path fix: register the operands first, multiply in the next
    // cycle. The forwarding logic and the multiplier are no longer in the
    // same clock cycle. Costs one extra cycle per multiply.
    logic signed [32:0] sa_q, sb_q;
    logic               go;
    assign full = sa_q * sb_q;
    always_ff @(posedge clk or negedge rst_n) begin
      if (!rst_n) begin
        sa_q <= '0; sb_q <= '0; go <= 1'b0; prod <= '0; m_done <= 1'b0;
      end else begin
        go <= start && !is_div;
        if (start && !is_div) begin
          sa_q <= sa; sb_q <= sb;
        end
        m_done <= go;
        if (go) prod <= full[63:0];
      end
    end
    assign m_busy = go;  // second cycle of the multiply
`endif
  end else begin : g_booth
    mul_booth u_mul (
        .clk, .rst_n,
        .start   (start && !is_div),
        .a, .b,
        .a_signed(a_sgn),
        .b_signed(b_sgn),
        .busy    (m_busy),
        .done    (m_done),
        .p       (prod)
    );
  end

  div_unit u_div (
      .clk, .rst_n,
      .start    (start && is_div),
      .a, .b,
      .is_signed(!md_op[0]),  // DIV, REM
      .busy     (d_busy),
      .done     (d_done),
      .quot, .rem
  );

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) op_q <= 3'd0;
    else if (start) op_q <= md_op;
  end

  assign busy = m_busy | d_busy;
  assign done = m_done | d_done;
  always_comb begin
    unique case (op_q)
      3'd0:          result = prod[31:0];
      3'd1, 3'd2, 3'd3: result = prod[63:32];
      3'd4, 3'd5:    result = quot;
      default:       result = rem;
    endcase
  end
endmodule
