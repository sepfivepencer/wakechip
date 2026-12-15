// npu.sv - WakeChip int8 matrix-multiply accelerator.
//
// Computes one 8-column output tile of a dense layer:
//
//   C[m][n] = post( sum_k A[m][k] * W[k][n] + bias[n] )   m < M, k < K, n < 8
//
// A (int8, M x K) and W (int8, K x 8) live in main memory; the DMA engine
// copies them in, the 8x8 systolic array multiplies, and the DMA writes C
// back, either as int32 or requantized to int8 (see npu_requant.sv).
// The CPU programs it through memory-mapped registers and polls STATUS.
//
// Flow for one START:
//   LD_BIAS  (optional) 8 words of bias
//   LD_A     (optional) A -> scratchpad. Skip it to reuse A for the next
//            column tile: the same input feeds every output column tile.
//   for each 8-deep slice kt of K:
//     LD_W   8x8 weight tile -> PE registers (16 words)
//     STREAM M rows of A through the array, accumulate into acc[m][0..7]
//   OUT      post-process and write C
//
// Register map (byte offsets):
//   0x00 CTRL   W  bit0 START, bit1 LOAD_A, bit2 OUT_INT8, bit3 RELU, bit4 USE_BIAS
//   0x04 STATUS R  bit0 BUSY, bit1 DONE (cleared by START)
//   0x08 A_ADDR    0x0C A_STRIDE (bytes between rows of A)
//   0x10 W_ADDR    0x14 W_STRIDE (bytes between rows of W)
//   0x18 C_ADDR    0x1C C_STRIDE (bytes between rows of C)
//   0x20 M         0x24 K (multiple of 8)
//   0x28 BIAS_ADDR 0x2C QMULT    0x30 QSHIFT
//   0x34 CYCLES R  busy cycles of the last operation
//
// DMA port: one 32-bit request per cycle; read data returns the next cycle.
module npu #(
    parameter int MAX_M  = 64,    // rows of A / C per operation
    parameter int SPAD_W = 4096   // A scratchpad, 64-bit words (M*K/8 <= SPAD_W)
) (
    input  logic        clk,
    input  logic        rst_n,
    // MMIO slave
    input  logic        mmio_we,
    input  logic [ 7:0] mmio_addr,
    input  logic [31:0] mmio_wdata,
    output logic [31:0] mmio_rdata,
    // DMA master
    output logic        dma_req,
    output logic        dma_we,
    output logic [31:0] dma_addr,
    output logic [31:0] dma_wdata,
    input  logic [31:0] dma_rdata,
    // status
    output logic        busy,
    output logic        irq_done
);
  localparam int ROWS = 8, COLS = 8;
  localparam int MW = $clog2(MAX_M + 1);
  localparam int SW = $clog2(SPAD_W);

  // ------------------------------------------------------------ registers
  logic [31:0] a_addr, a_stride, w_addr, w_stride, c_addr, c_stride, bias_addr;
  logic signed [31:0] qmult;
  logic [5:0]  qshift;
  logic [MW-1:0] m_rows;
  logic [15:0] k_len;
  logic        f_load_a, f_int8, f_relu, f_bias;
  logic        done_flag;
  logic [31:0] cycles;

  typedef enum logic [2:0] {IDLE, LD_BIAS, LD_A, LD_W, STREAM, OUT, FINISH} state_e;
  state_e state;
  logic start;
  assign start = mmio_we && mmio_addr == 8'h00 && mmio_wdata[0] && state == IDLE;
  assign busy = (state != IDLE);

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      a_addr <= '0; a_stride <= '0; w_addr <= '0; w_stride <= '0;
      c_addr <= '0; c_stride <= '0; bias_addr <= '0; qmult <= 32'sd1; qshift <= '0;
      m_rows <= '0; k_len <= '0;
      f_load_a <= 1'b0; f_int8 <= 1'b0; f_relu <= 1'b0; f_bias <= 1'b0;
    end else if (mmio_we && state == IDLE) begin
      unique case (mmio_addr)
        8'h00: {f_bias, f_relu, f_int8, f_load_a} <= mmio_wdata[4:1];
        8'h08: a_addr <= mmio_wdata;
        8'h0C: a_stride <= mmio_wdata;
        8'h10: w_addr <= mmio_wdata;
        8'h14: w_stride <= mmio_wdata;
        8'h18: c_addr <= mmio_wdata;
        8'h1C: c_stride <= mmio_wdata;
        8'h20: m_rows <= mmio_wdata[MW-1:0];
        8'h24: k_len <= mmio_wdata[15:0];
        8'h28: bias_addr <= mmio_wdata;
        8'h2C: qmult <= mmio_wdata;
        8'h30: qshift <= mmio_wdata[5:0];
        default: ;
      endcase
    end
  end

  always_comb begin
    unique case (mmio_addr)
      8'h04: mmio_rdata = {30'b0, done_flag, busy};
      8'h08: mmio_rdata = a_addr;
      8'h0C: mmio_rdata = a_stride;
      8'h10: mmio_rdata = w_addr;
      8'h14: mmio_rdata = w_stride;
      8'h18: mmio_rdata = c_addr;
      8'h1C: mmio_rdata = c_stride;
      8'h20: mmio_rdata = 32'(m_rows);
      8'h24: mmio_rdata = {16'b0, k_len};
      8'h28: mmio_rdata = bias_addr;
      8'h2C: mmio_rdata = qmult;
      8'h30: mmio_rdata = {26'b0, qshift};
      8'h34: mmio_rdata = cycles;
      default: mmio_rdata = 32'b0;
    endcase
  end

  // ------------------------------------------------------------ storage
  logic [63:0] spad[SPAD_W];                 // A, 8 int8 per word
  logic signed [31:0] acc[MAX_M][COLS];      // accumulators
  logic signed [31:0] bias[COLS];

  // ------------------------------------------------------------ array
  logic             arr_w_we;
  logic [2:0]       arr_w_row;
  logic [63:0]      arr_w_data;
  logic [ROWS*8-1:0] arr_a;
  logic [COLS*32-1:0] arr_p;

  npu_array #(.ROWS(ROWS), .COLS(COLS)) u_array (
      .clk, .rst_n, .w_we(arr_w_we), .w_row(arr_w_row), .w_data(arr_w_data),
      .a_in(arr_a), .psum_out(arr_p)
  );

  // ------------------------------------------------------------ counters
  logic [15:0] kt, kt_n;          // current K slice, number of slices
  /* verilator lint_off UNUSEDSIGNAL */
  logic [12:0] kw;                // 64-bit words per A row = K/8
  /* verilator lint_on UNUSEDSIGNAL */
  assign kt_n = k_len >> 3;
  assign kw = k_len[15:3];

  // DMA read issue: rows i < rd_rows, words j < rd_words per row
  logic [MW-1:0] rd_i, rd_rows;
  logic [12:0]   rd_j, rd_words;
  logic [31:0]   rd_row_addr, rd_stride;
  logic [SW-1:0] rd_sp_row;          // scratchpad word index of this A row
  logic          rd_active;
  // what comes back next cycle
  logic          ret_v, ret_last;
  /* verilator lint_off UNUSEDSIGNAL */
  logic [MW-1:0] ret_i;              // only the low bits pick a weight row
  logic [12:0]   ret_j;              // only the low bits pick a bias/half
  /* verilator lint_on UNUSEDSIGNAL */
  logic [SW-1:0] ret_sp;
  logic [31:0]   w_lo;               // low half of a weight row

  logic rd_last;
  assign rd_last = rd_active && (rd_j == rd_words - 13'd1) && (rd_i == rd_rows - MW'(1));

  // STREAM
  logic [MW:0]   t;                  // stream cycle
  logic [SW-1:0] s_idx;              // spad index of row t, slice kt
  logic [63:0]   vec;                // A[t][kt*8 +: 8], or 0 once t >= M
  logic [7:0]    skew[1:ROWS-1][ROWS-1];

  // OUT
  logic [MW-1:0] o_m;
  logic [2:0]    o_c;                // element (column) index
  logic [31:0]   o_row_addr;
  logic [23:0]   pack;              // int8 results waiting for a full word
  logic signed [31:0] o_v;
  logic signed [7:0]  o_q;

  // De-skew: which accumulator row each column's bottom output belongs to.
  logic [MW:0]   col_idx[COLS];
  logic [$clog2(MAX_M)-1:0] col_row[COLS];
  logic          col_hit[COLS];
  logic [31:0]   w_tile;             // address of the current 8-row W tile
  for (genvar c = 0; c < COLS; c++) begin : g_deskew
    assign col_idx[c] = t - (MW+1)'(ROWS + c);
    assign col_row[c] = col_idx[c][$clog2(MAX_M)-1:0];
    assign col_hit[c] = (t >= (MW+1)'(ROWS + c)) && (col_idx[c] < {1'b0, m_rows});
  end

  // ------------------------------------------------------------ datapath
  assign vec = (t < (MW+1)'(m_rows)) ? spad[s_idx] : 64'd0;
  assign arr_a[7:0] = vec[7:0];
  for (genvar r = 1; r < ROWS; r++) begin : g_skew
    assign arr_a[8*r+:8] = skew[r][r-1];
  end

  // Element being written out: acc + bias, then ReLU (int32) or requant (int8).
  logic signed [31:0] o_sum;
  assign o_sum = acc[o_m[$clog2(MAX_M)-1:0]][o_c] + (f_bias ? bias[o_c] : 32'sd0);
  assign o_v = (f_relu && o_sum < 0) ? 32'sd0 : o_sum;
  npu_requant u_rq (.v(o_sum), .mult(qmult), .shift(qshift), .relu(f_relu), .y(o_q));

  // DMA request mux
  always_comb begin
    dma_req = 1'b0; dma_we = 1'b0; dma_addr = '0; dma_wdata = '0;
    if (rd_active) begin
      dma_req = 1'b1;
      dma_addr = rd_row_addr + {17'b0, rd_j, 2'b00};
    end else if (state == OUT) begin
      if (!f_int8) begin
        dma_req = 1'b1; dma_we = 1'b1;
        dma_addr = o_row_addr + {27'b0, o_c, 2'b00};
        dma_wdata = o_v;
      end else if (o_c[1:0] == 2'd3) begin
        dma_req = 1'b1; dma_we = 1'b1;
        dma_addr = o_row_addr + (o_c[2] ? 32'd4 : 32'd0);
        dma_wdata = {o_q, pack};  // bytes 0..2 came in earlier
      end
    end
  end

  // ------------------------------------------------------------ control
  task automatic start_read(input logic [31:0] base, input logic [31:0] stride,
                            input logic [MW-1:0] rows, input logic [12:0] words);
    rd_active <= 1'b1;
    rd_i <= '0; rd_j <= '0;
    rd_rows <= rows; rd_words <= words;
    rd_row_addr <= base; rd_stride <= stride;
    rd_sp_row <= '0;
  endtask

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state <= IDLE;
      done_flag <= 1'b0; cycles <= '0;
      rd_active <= 1'b0; rd_i <= '0; rd_j <= '0; rd_rows <= '0; rd_words <= '0;
      rd_row_addr <= '0; rd_stride <= '0; rd_sp_row <= '0;
      ret_v <= 1'b0; ret_last <= 1'b0; ret_i <= '0; ret_j <= '0; ret_sp <= '0;
      w_lo <= '0; kt <= '0; t <= '0; s_idx <= '0; w_tile <= '0;
      o_m <= '0; o_c <= '0; o_row_addr <= '0; pack <= '0;
      arr_w_we <= 1'b0; arr_w_row <= '0; arr_w_data <= '0;
      irq_done <= 1'b0;
      for (int c = 0; c < COLS; c++) bias[c] <= '0;
      for (int r = 1; r < ROWS; r++)
        for (int d = 0; d < ROWS - 1; d++) skew[r][d] <= '0;
    end else begin
      irq_done <= 1'b0;
      arr_w_we <= 1'b0;
      if (busy) cycles <= cycles + 32'd1;

      // ---- DMA read issue ----
      ret_v <= rd_active;
      ret_last <= rd_last;
      ret_i <= rd_i; ret_j <= rd_j; ret_sp <= rd_sp_row + SW'(rd_j >> 1);
      if (rd_active) begin
        if (rd_j == rd_words - 13'd1) begin
          rd_j <= '0;
          rd_i <= rd_i + MW'(1);
          rd_row_addr <= rd_row_addr + rd_stride;
          rd_sp_row <= rd_sp_row + SW'(kw);
          if (rd_last) rd_active <= 1'b0;
        end else rd_j <= rd_j + 13'd1;
      end

      // ---- skew registers shift every cycle ----
      for (int r = 1; r < ROWS; r++) begin
        skew[r][0] <= vec[8*r+:8];
        for (int d = 1; d < ROWS - 1; d++) skew[r][d] <= skew[r][d-1];
      end

      unique case (state)
        IDLE: if (start) begin
          done_flag <= 1'b0;
          cycles <= '0;
          kt <= '0;
          w_tile <= w_addr;
          for (int m = 0; m < MAX_M; m++)
            for (int c = 0; c < COLS; c++) acc[m][c] <= '0;
          if (mmio_wdata[4]) begin
            state <= LD_BIAS; start_read(bias_addr, 32'd0, MW'(1), 13'd8);
          end else if (mmio_wdata[1]) begin
            state <= LD_A; start_read(a_addr, a_stride, m_rows, k_len[14:2]);
          end else begin
            state <= LD_W; start_read(w_addr, w_stride, MW'(ROWS), 13'd2);
          end
        end

        LD_BIAS: if (ret_v) begin
          bias[ret_j[2:0]] <= dma_rdata;
          if (ret_last) begin
            if (f_load_a) begin
              state <= LD_A; start_read(a_addr, a_stride, m_rows, k_len[14:2]);
            end else begin
              state <= LD_W; start_read(w_addr, w_stride, MW'(ROWS), 13'd2);
            end
          end
        end

        LD_A: if (ret_v) begin
          if (ret_j[0]) spad[ret_sp][63:32] <= dma_rdata;
          else spad[ret_sp][31:0] <= dma_rdata;
          if (ret_last) begin
            state <= LD_W; start_read(w_addr, w_stride, MW'(ROWS), 13'd2);
          end
        end

        LD_W: if (ret_v) begin
          if (!ret_j[0]) w_lo <= dma_rdata;
          else begin
            arr_w_we <= 1'b1;
            arr_w_row <= ret_i[2:0];
            arr_w_data <= {dma_rdata, w_lo};
          end
          if (ret_last) begin
            state <= STREAM;
            t <= '0;
            s_idx <= SW'(kt);
          end
        end

        STREAM: begin
          // bottom of column c now holds the dot product for row t - 8 - c
          for (int c = 0; c < COLS; c++) begin
            if (col_hit[c]) acc[col_row[c]][c] <= acc[col_row[c]][c] + $signed(arr_p[32*c+:32]);
          end
          t <= t + 1'b1;
          s_idx <= s_idx + SW'(kw);
          if (t == {1'b0, m_rows} + (MW+1)'(ROWS + COLS - 2)) begin
            if (kt + 16'd1 == kt_n) begin
              state <= OUT;
              o_m <= '0; o_c <= '0; o_row_addr <= c_addr;
            end else begin
              kt <= kt + 16'd1;
              w_tile <= w_tile + {w_stride[28:0], 3'b000};  // next 8 rows of W
              state <= LD_W;
              start_read(w_tile + {w_stride[28:0], 3'b000}, w_stride, MW'(ROWS), 13'd2);
            end
          end
        end

        OUT: begin
          pack <= {o_q, pack[23:8]};
          o_c <= o_c + 3'd1;
          if (o_c == 3'd7) begin
            o_m <= o_m + MW'(1);
            o_row_addr <= o_row_addr + c_stride;
            if (o_m == m_rows - MW'(1)) state <= FINISH;
          end
        end

        FINISH: begin
          state <= IDLE;
          done_flag <= 1'b1;
          irq_done <= 1'b1;
        end

        // verilator coverage_off
        default: state <= IDLE;
        // verilator coverage_on
      endcase
    end
  end
endmodule
