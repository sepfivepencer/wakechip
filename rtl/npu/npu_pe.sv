// npu_pe.sv - one processing element of the weight-stationary systolic array.
//
// The weight w sits still (it is "stationary"). Every cycle:
//   * the activation coming from the left is multiplied by w and added to
//     the partial sum coming from above; the result goes down (registered);
//   * the activation is passed on to the right (registered).
// int8 x int8 = 16-bit product, accumulated in 32 bits.
module npu_pe (
    input  logic              clk,
    input  logic              rst_n,
    input  logic              w_we,
    input  logic signed [7:0] w_in,
    input  logic signed [7:0] a_in,
    input  logic signed [31:0] psum_in,
    output logic signed [7:0] a_out,
    output logic signed [31:0] psum_out
);
  logic signed [7:0] w;
  logic signed [15:0] prod;
  assign prod = a_in * w;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      w <= '0;
      a_out <= '0;
      psum_out <= '0;
    end else begin
      if (w_we) w <= w_in;
      a_out <= a_in;
      psum_out <= psum_in + 32'(prod);
    end
  end
endmodule
