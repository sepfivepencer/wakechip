// mul_shiftadd.sv - sequential shift-and-add multiplier, 32 x 32 -> 64.
//
// Pencil-and-paper binary multiplication: for each bit of the multiplier,
// if the bit is 1 add the (shifted) multiplicand to the accumulator.
// One multiplier bit per clock, so a multiply takes 32 RUN cycles.
//
// Signed operands are handled the simple way: multiply the magnitudes as
// unsigned numbers, then negate the result if exactly one operand was
// negative. a_signed / b_signed select RISC-V MUL/MULH (both signed),
// MULHSU (a signed, b unsigned) or MULHU (both unsigned).
//
// Handshake: pulse start while !busy. done pulses for one cycle when p is
// valid; p then holds until the next start.
module mul_shiftadd (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        start,
    input  logic [31:0] a,
    input  logic [31:0] b,
    input  logic        a_signed,
    input  logic        b_signed,
    output logic        busy,
    output logic        done,
    output logic [63:0] p
);
  typedef enum logic [1:0] {IDLE, RUN, FINISH} state_e;
  state_e state;

  logic [63:0] mcand;   // multiplicand, shifted left each step
  logic [31:0] mplier;  // multiplier, shifted right each step
  logic [63:0] acc;
  logic [ 4:0] cnt;
  logic        neg;

  logic        a_neg, b_neg;
  logic [31:0] a_mag, b_mag;

  assign a_neg = a_signed & a[31];
  assign b_neg = b_signed & b[31];
  // Two's complement magnitude. |-2^31| = 2^31 still fits in 32 unsigned bits.
  assign a_mag = a_neg ? (~a + 32'd1) : a;
  assign b_mag = b_neg ? (~b + 32'd1) : b;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state  <= IDLE;
      mcand  <= '0;
      mplier <= '0;
      acc    <= '0;
      cnt    <= '0;
      neg    <= 1'b0;
      done   <= 1'b0;
      p      <= '0;
    end else begin
      done <= 1'b0;
      unique case (state)
        IDLE: begin
          if (start) begin
            mcand  <= {32'b0, a_mag};
            mplier <= b_mag;
            acc    <= '0;
            cnt    <= '0;
            neg    <= a_neg ^ b_neg;
            state  <= RUN;
          end
        end
        RUN: begin
          if (mplier[0]) acc <= acc + mcand;
          mcand  <= mcand << 1;
          mplier <= mplier >> 1;
          cnt    <= cnt + 5'd1;
          if (cnt == 5'd31) state <= FINISH;
        end
        FINISH: begin
          p     <= neg ? (~acc + 64'd1) : acc;
          done  <= 1'b1;
          state <= IDLE;
        end
        // verilator coverage_off
        default: state <= IDLE;
        // verilator coverage_on
      endcase
    end
  end

  assign busy = (state != IDLE);
endmodule
