// div_unit.sv - sequential restoring divider, 32 / 32, one quotient bit per
// cycle (32 RUN cycles). Same start/busy/done handshake as the multipliers.
//
// Restoring division is long division in binary: shift the next dividend bit
// into the partial remainder; if remainder >= divisor, subtract and write a 1
// into the quotient, else write a 0 (and "restore" by not subtracting).
//
// Signed division divides magnitudes and fixes the signs afterwards:
// quotient is negative if the signs differ, remainder takes the dividend's sign.
// RISC-V special cases (no traps):
//   x / 0       -> quotient all ones (-1), remainder x
//   INT_MIN / -1 -> quotient INT_MIN, remainder 0  (falls out naturally)
module div_unit (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        start,
    input  logic [31:0] a,         // dividend
    input  logic [31:0] b,         // divisor
    input  logic        is_signed,
    output logic        busy,
    output logic        done,
    output logic [31:0] quot,
    output logic [31:0] rem
);
  typedef enum logic [1:0] {IDLE, RUN, FINISH} state_e;
  state_e state;

  logic [31:0] dvd;  // dividend bits still to shift in (becomes the quotient)
  logic [31:0] dvs;
  logic [31:0] r;    // partial remainder (always < divisor)
  logic [ 4:0] cnt;
  logic        q_neg, r_neg, by_zero;
  logic [31:0] a_orig;

  logic        a_neg, b_neg;
  logic [31:0] a_mag, b_mag;
  assign a_neg = is_signed & a[31];
  assign b_neg = is_signed & b[31];
  assign a_mag = a_neg ? (~a + 32'd1) : a;
  assign b_mag = b_neg ? (~b + 32'd1) : b;

  logic [32:0] r_shift, r_sub;
  assign r_shift = {r, dvd[31]};
  assign r_sub   = r_shift - {1'b0, dvs};

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state <= IDLE;
      dvd <= '0; dvs <= '0; r <= '0; cnt <= '0;
      q_neg <= 1'b0; r_neg <= 1'b0; by_zero <= 1'b0; a_orig <= '0;
      done <= 1'b0; quot <= '0; rem <= '0;
    end else begin
      done <= 1'b0;
      unique case (state)
        IDLE: if (start) begin
          dvd <= a_mag;
          dvs <= b_mag;
          r <= '0;
          cnt <= '0;
          q_neg <= a_neg ^ b_neg;
          r_neg <= a_neg;
          by_zero <= (b == 32'd0);
          a_orig <= a;
          state <= RUN;
        end
        RUN: begin
          if (!r_sub[32]) begin  // no borrow: remainder >= divisor
            r   <= r_sub[31:0];
            dvd <= {dvd[30:0], 1'b1};
          end else begin
            r   <= r_shift[31:0];
            dvd <= {dvd[30:0], 1'b0};
          end
          cnt <= cnt + 5'd1;
          if (cnt == 5'd31) state <= FINISH;
        end
        FINISH: begin
          if (by_zero) begin
            quot <= 32'hFFFF_FFFF;
            rem  <= a_orig;
          end else begin
            quot <= q_neg ? (~dvd + 32'd1) : dvd;
            rem  <= r_neg ? (~r + 32'd1) : r;
          end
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
