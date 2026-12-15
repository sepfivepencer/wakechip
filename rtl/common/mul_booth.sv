// mul_booth.sv - sequential radix-4 (modified) Booth multiplier, 32 x 32 -> 64.
//
// Booth recoding looks at the multiplier two bits at a time, plus one bit of
// overlap, and turns each group into a digit in {-2, -1, 0, +1, +2}:
//
//   b[2i+1] b[2i] b[2i-1] | digit      b[2i+1] b[2i] b[2i-1] | digit
//      0      0     0     |   0           1      0     0     |  -2
//      0      0     1     |  +1           1      0     1     |  -1
//      0      1     0     |  +1           1      1     0     |  -1
//      0      1     1     |  +2           1      1     1     |   0
//
// Every digit is cheap: 0, +-M, or +-2M (a shift). Because the digits are
// signed, Booth multiplies two's complement numbers directly; no magnitude
// and negate steps. Two bits per clock: 17 RUN cycles instead of 32.
//
// To support unsigned operands too, both inputs are extended to 34 bits
// (sign-extended if signed, zero-extended if not). A 34-bit signed value
// can hold any 32-bit signed or unsigned value, and 34 is even, so it splits
// into 17 radix-4 digits. The low 64 bits of the 68-bit result are the
// answer.
//
// Same handshake as mul_shiftadd.
module mul_booth (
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

  logic [67:0] mcand;   // M, sign-extended to 68 bits, shifted left 2 per step
  logic [34:0] mplier;  // {B_ext[33:0], b[-1] = 0}, shifted right 2 per step
  logic [67:0] acc;
  logic [ 4:0] cnt;

  logic [33:0] a_ext, b_ext;
  assign a_ext = {{2{a_signed & a[31]}}, a};
  assign b_ext = {{2{b_signed & b[31]}}, b};

  // Partial product for the current Booth digit.
  logic [67:0] pp;
  always_comb begin
    unique case (mplier[2:0])
      3'b000, 3'b111: pp = '0;
      3'b001, 3'b010: pp = mcand;
      3'b011:         pp = mcand << 1;
      3'b100:         pp = ~(mcand << 1) + 68'd1;
      3'b101, 3'b110: pp = ~mcand + 68'd1;
      // verilator coverage_off
      default:        pp = '0;
      // verilator coverage_on
    endcase
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state  <= IDLE;
      mcand  <= '0;
      mplier <= '0;
      acc    <= '0;
      cnt    <= '0;
      done   <= 1'b0;
      p      <= '0;
    end else begin
      done <= 1'b0;
      unique case (state)
        IDLE: begin
          if (start) begin
            mcand  <= {{34{a_ext[33]}}, a_ext};
            mplier <= {b_ext, 1'b0};
            acc    <= '0;
            cnt    <= '0;
            state  <= RUN;
          end
        end
        RUN: begin
          acc    <= acc + pp;
          mcand  <= mcand << 2;
          mplier <= {{2{mplier[34]}}, mplier[34:2]};
          cnt    <= cnt + 5'd1;
          if (cnt == 5'd16) state <= FINISH;
        end
        FINISH: begin
          p     <= acc[63:0];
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
