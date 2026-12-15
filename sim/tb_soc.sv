// tb_soc.sv - Verilator --binary testbench: clock, reset, memory and the
// simulation-only MMIO devices around one core.
//
//   0x0000_0000  RAM (1 MiB, aliased)
//   0x1000_0000  UART TX: store a byte -> printed to stdout
//   0x1000_0004  EXIT:    store 0 -> pass, anything else -> fail code
//
// Plusargs: +hex=<program.hex>  +max_cycles=<n>  +quiet
// Build with -DCORE_PIPE for the pipelined core (default: single-cycle).
module tb_soc;
  logic clk = 1'b0;
  logic rst_n = 1'b0;
  always #5 clk = ~clk;

  logic [31:0] imem_addr, imem_rdata, dmem_addr, dmem_wdata, dmem_rdata, ram_rdata;
  logic dmem_re, dmem_we, retire, halt, illegal;
  logic [3:0] dmem_wstrb;
  logic [31:0] st_lu, st_fl, st_md;

`ifdef CORE_PIPE
`ifdef BOOTH_MUL
  localparam string CORE = "pipe-booth";
  localparam bit FAST_MUL = 1'b0;
`else
  localparam string CORE = "pipe";
  localparam bit FAST_MUL = 1'b1;
`endif
  core_pipe #(.FAST_MUL(FAST_MUL)) u_core (
      .clk, .rst_n, .imem_addr, .imem_rdata, .dmem_addr, .dmem_re, .dmem_we,
      .dmem_wstrb, .dmem_wdata, .dmem_rdata, .retire, .halt, .illegal,
      .stat_load_use(st_lu), .stat_flush(st_fl), .stat_md_stall(st_md)
  );
`else
  localparam string CORE = "single";
  core_single u_core (
      .clk, .rst_n, .imem_addr, .imem_rdata, .dmem_addr, .dmem_re, .dmem_we,
      .dmem_wstrb, .dmem_wdata, .dmem_rdata, .retire, .halt, .illegal
  );
  assign st_lu = 0; assign st_fl = 0; assign st_md = 0;
`endif

  logic is_mmio;
  assign is_mmio = (dmem_addr[31:28] == 4'h1);

  sim_ram u_ram (
      .clk, .i_addr(imem_addr), .i_rdata(imem_rdata),
      .d_addr(dmem_addr), .d_we(dmem_we && !is_mmio), .d_wstrb(dmem_wstrb),
      .d_wdata(dmem_wdata), .d_rdata(ram_rdata)
  );
  assign dmem_rdata = is_mmio ? 32'h0 : ram_rdata;

  longint cycles = 0, instret = 0, max_cycles = 10_000_000;
  bit quiet = 0;

  task automatic finish(input int code, input string why);
    if (!quiet || code != 0)
      $display("\n[tb] %s core: %s (code %0d)", CORE, why, code);
    $display("WAKECHIP_STATS core=%s cycles=%0d instret=%0d load_use=%0d flush=%0d md_stall=%0d code=%0d",
             CORE, cycles, instret, st_lu, st_fl, st_md, code);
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
      if (dmem_we && is_mmio) begin
        if (dmem_addr[3:0] == 4'h0) $write("%c", dmem_wdata[7:0]);
        else if (dmem_addr[3:0] == 4'h4)
          finish(int'(dmem_wdata), dmem_wdata == 0 ? "PASS" : "FAIL");
      end
      if (illegal) finish(-2, $sformatf("illegal instruction"));
      if (halt) finish(-3, "ECALL/EBREAK");
      if (cycles >= max_cycles) finish(-1, "timeout");
    end
  end
endmodule
