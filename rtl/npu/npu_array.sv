// npu_array.sv - ROWS x COLS weight-stationary systolic array (TPU style).
//
//            col 0     col 1          col COLS-1
//  a[0] -> [PE 0,0]->[PE 0,1]-> ... ->[PE 0,C-1]
//             |         |                |        psums flow DOWN
//  a[1] -> [PE 1,0]->[PE 1,1]-> ...
//             :         :
//          psum[0]   psum[1]   ...  psum[C-1]     (bottom outputs)
//
// PE(r,c) holds weight W[r][c]. Row r of the array is fed activation element
// k = r. If row r's input is delayed (skewed) by r cycles, then column c's
// bottom output at cycle u is sum_r A[m][r] * W[r][c] for m = u - ROWS - c.
// The skewing and de-skewing are done by the controller (npu.sv).
module npu_array #(
    parameter int ROWS = 8,
    parameter int COLS = 8
) (
    input  logic                 clk,
    input  logic                 rst_n,
    // weight load: one array row at a time, COLS int8 values
    input  logic                 w_we,
    input  logic [$clog2(ROWS)-1:0] w_row,
    input  logic [COLS*8-1:0]    w_data,
    // skewed activations, one int8 per array row
    input  logic [ROWS*8-1:0]    a_in,
    // bottom partial sums, one int32 per column
    output logic [COLS*32-1:0]   psum_out
);
  logic signed [7:0]  a_h[ROWS][COLS+1];  // horizontal activation wires
  logic signed [31:0] p_v[ROWS+1][COLS];  // vertical partial-sum wires

  for (genvar r = 0; r < ROWS; r++) begin : g_r
    assign a_h[r][0] = a_in[8*r+:8];
    for (genvar c = 0; c < COLS; c++) begin : g_c
      npu_pe u_pe (
          .clk, .rst_n,
          .w_we    (w_we && w_row == r[$clog2(ROWS)-1:0]),
          .w_in    (w_data[8*c+:8]),
          .a_in    (a_h[r][c]),
          .psum_in (p_v[r][c]),
          .a_out   (a_h[r][c+1]),
          .psum_out(p_v[r+1][c])
      );
    end
  end

  for (genvar c = 0; c < COLS; c++) begin : g_out
    assign p_v[0][c] = '0;
    assign psum_out[32*c+:32] = p_v[ROWS][c];
  end

  // The last column's activation outputs go nowhere.
  logic unused;
  always_comb begin
    unused = 1'b0;
    for (int r = 0; r < ROWS; r++) unused = unused ^ (^a_h[r][COLS]);
  end
endmodule
