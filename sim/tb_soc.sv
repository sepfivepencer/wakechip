// tb_soc.sv - Verilator --binary testbench: clock, reset, memory and the
// simulation-only MMIO devices around one core or the full SoC.
//
//   0x0000_0000  RAM (1 MiB, aliased)
//   0x1000_0000  UART TX: store a byte -> printed to stdout
//   0x1000_0004  EXIT:    store 0 -> pass, anything else -> fail code
//   0x2000_0000  NPU       (SOC build only)
//   0x3000_0000  wake unit (SOC build only)
//
// Plusargs: +hex=<program.hex> +feat=<data.hex> +max_cycles=<n> +quiet
// Defines:  (none) single-cycle core, -DCORE_PIPE pipelined core,
//           -DCORE_PIPE -DBOOTH_MUL pipelined with Booth multiplier,
//           -DSOC full WakeChip SoC (pipelined core + NPU + wake unit).
module tb_soc;
  logic clk = 1'b0;
  logic rst_n = 1'b0;
  always #5 clk = ~clk;

  logic [31:0] imem_addr, imem_rdata, dmem_addr, dmem_wdata, ram_rdata;
  logic dmem_we, retire, halt, illegal;
  logic [3:0] dmem_wstrb;
  logic [31:0] st_lu, st_fl, st_md;
  logic io_we;
  logic [31:0] io_addr, io_wdata;
  logic x_req, x_we;
  logic [31:0] x_addr, x_wdata, x_rdata;
  logic wake, npu_busy;

`ifdef SOC
  localparam string CORE = "soc";
  wakechip_soc u_soc (
      .clk, .rst_n, .imem_addr, .imem_rdata,
      .ram_addr(dmem_addr), .ram_we(dmem_we), .ram_wstrb(dmem_wstrb),
      .ram_wdata(dmem_wdata), .ram_rdata,
      .dma_req(x_req), .dma_we(x_we), .dma_addr(x_addr), .dma_wdata(x_wdata),
      .dma_rdata(x_rdata),
      .io_we, .io_addr, .io_wdata,
      .wake, .npu_busy, .retire, .halt, .illegal,
      .stat_load_use(st_lu), .stat_flush(st_fl), .stat_md_stall(st_md)
  );
`else
  logic dmem_re, dmem_we_core;
  logic [31:0] dmem_rdata;
  logic is_io;
  assign is_io = (dmem_addr[31:28] == 4'h1);
  assign dmem_we = dmem_we_core && !is_io;
  assign io_we = dmem_we_core && is_io;
  assign io_addr = dmem_addr;
  assign io_wdata = dmem_wdata;
  assign dmem_rdata = is_io ? 32'h0 : ram_rdata;
  assign x_req = 1'b0;
  assign x_we = 1'b0;
  assign x_addr = '0;
  assign x_wdata = '0;
  assign wake = 1'b0;
  assign npu_busy = 1'b0;
`ifdef CORE_PIPE
`ifdef BOOTH_MUL
  localparam string CORE = "pipe-booth";
  localparam bit FAST_MUL = 1'b0;
`else
  localparam string CORE = "pipe";
  localparam bit FAST_MUL = 1'b1;
`endif
  core_pipe #(.FAST_MUL(FAST_MUL)) u_core (
      .clk, .rst_n, .imem_addr, .imem_rdata, .dmem_addr, .dmem_re,
      .dmem_we(dmem_we_core), .dmem_wstrb, .dmem_wdata, .dmem_rdata, .retire, .halt,
      .illegal, .stat_load_use(st_lu), .stat_flush(st_fl), .stat_md_stall(st_md)
  );
`else
  localparam string CORE = "single";
  core_single u_core (
      .clk, .rst_n, .imem_addr, .imem_rdata, .dmem_addr, .dmem_re,
      .dmem_we(dmem_we_core), .dmem_wstrb, .dmem_wdata, .dmem_rdata, .retire, .halt,
      .illegal
  );
  assign st_lu = 0;
  assign st_fl = 0;
  assign st_md = 0;
`endif
`endif

  sim_ram u_ram (
      .clk, .i_addr(imem_addr), .i_rdata(imem_rdata),
      .d_addr(dmem_addr), .d_we(dmem_we), .d_wstrb(dmem_wstrb),
      .d_wdata(dmem_wdata), .d_rdata(ram_rdata),
      .x_req, .x_we, .x_addr, .x_wdata, .x_rdata
  );

  longint cycles = 0, instret = 0, max_cycles = 50_000_000, npu_cycles = 0, wakes = 0;
  bit quiet = 0;

  task automatic finish(input int code, input string why);
    if (!quiet || code != 0)
      $display("\n[tb] %s core: %s (code %0d)", CORE, why, code);
    $display("WAKECHIP_STATS core=%s cycles=%0d instret=%0d load_use=%0d flush=%0d md_stall=%0d npu_busy=%0d wakes=%0d code=%0d",
             CORE, cycles, instret, st_lu, st_fl, st_md, npu_cycles, wakes, code);
    if (code != 0) $fatal(1, "test failed");
    $finish;
  endtask

  initial begin
    if ($value$plusargs("max_cycles=%d", max_cycles)) ;
    quiet = $test$plusargs("quiet");
    repeat (3) @(posedge clk);
    rst_n = 1'b1;
  end

  always @(posedge clk) begin
    if (rst_n) begin
      cycles <= cycles + 1;
      if (retire) instret <= instret + 1;
      if (npu_busy) npu_cycles <= npu_cycles + 1;
      if (wake) begin
        wakes <= wakes + 1;
        $display("[tb] WAKE pin high at cycle %0d", cycles);
      end
      if (io_we) begin
        if (io_addr[3:0] == 4'h0) $write("%c", io_wdata[7:0]);
        else if (io_addr[3:0] == 4'h4)
          finish(int'(io_wdata), io_wdata == 0 ? "PASS" : "FAIL");
      end
      if (illegal) finish(-2, $sformatf("illegal instruction"));
      if (halt) finish(-3, "ECALL/EBREAK");
      if (cycles >= max_cycles) finish(-1, "timeout");
    end
  end
endmodule
