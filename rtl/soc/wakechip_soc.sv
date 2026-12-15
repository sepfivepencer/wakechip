// wakechip_soc.sv - the WakeChip SoC: pipelined RV32IM core + NPU + wake unit.
//
// Memory map (data side):
//   0x0xxx_xxxx  RAM (outside this module: instruction, data and DMA ports)
//   0x1xxx_xxxx  external I/O (passed out: simulation UART / exit)
//   0x2000_0000  NPU registers
//   0x3000_0000  wake unit registers
//
// RAM sits outside so the testbench can use a simulation model and the
// synthesis flow can treat it as an SRAM macro.
module wakechip_soc (
    input  logic        clk,
    input  logic        rst_n,
    // instruction RAM port
    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,
    // data RAM port (CPU)
    output logic [31:0] ram_addr,
    output logic        ram_we,
    output logic [ 3:0] ram_wstrb,
    output logic [31:0] ram_wdata,
    input  logic [31:0] ram_rdata,
    // DMA RAM port (NPU), read data 1 cycle after the request
    output logic        dma_req,
    output logic        dma_we,
    output logic [31:0] dma_addr,
    output logic [31:0] dma_wdata,
    input  logic [31:0] dma_rdata,
    // external I/O window 0x1xxx_xxxx
    output logic        io_we,
    output logic [31:0] io_addr,
    output logic [31:0] io_wdata,
    // status
    output logic        wake,
    output logic        npu_busy,
    output logic        retire,
    output logic        halt,
    output logic        illegal,
    output logic [31:0] stat_load_use,
    output logic [31:0] stat_flush,
    output logic [31:0] stat_md_stall
);
  logic [31:0] d_addr, d_wdata, d_rdata;
  logic        d_re, d_we;
  logic [ 3:0] d_wstrb;

  core_pipe #(.FAST_MUL(1'b1)) u_core (
      .clk, .rst_n, .imem_addr, .imem_rdata,
      .dmem_addr(d_addr), .dmem_re(d_re), .dmem_we(d_we), .dmem_wstrb(d_wstrb),
      .dmem_wdata(d_wdata), .dmem_rdata(d_rdata),
      .retire, .halt, .illegal, .stat_load_use, .stat_flush, .stat_md_stall
  );

  logic sel_ram, sel_io, sel_npu, sel_wake;
  assign sel_ram  = d_addr[31:28] == 4'h0;
  assign sel_io   = d_addr[31:28] == 4'h1;
  assign sel_npu  = d_addr[31:28] == 4'h2;
  assign sel_wake = d_addr[31:28] == 4'h3;

  assign ram_addr  = d_addr;
  assign ram_we    = d_we && sel_ram;
  assign ram_wstrb = d_wstrb;
  assign ram_wdata = d_wdata;
  assign io_we     = d_we && sel_io;
  assign io_addr   = d_addr;
  assign io_wdata  = d_wdata;

  logic [31:0] npu_rdata, wake_rdata;
  logic npu_irq;

  npu u_npu (
      .clk, .rst_n,
      .mmio_we(d_we && sel_npu), .mmio_addr(d_addr[7:0]), .mmio_wdata(d_wdata),
      .mmio_rdata(npu_rdata),
      .dma_req, .dma_we, .dma_addr, .dma_wdata, .dma_rdata,
      .busy(npu_busy), .irq_done(npu_irq)
  );

  wake_regs u_wake (
      .clk, .rst_n,
      .mmio_we(d_we && sel_wake), .mmio_addr(d_addr[7:0]), .mmio_wdata(d_wdata),
      .mmio_rdata(wake_rdata), .wake
  );

  always_comb begin
    unique case (1'b1)
      sel_npu:  d_rdata = npu_rdata;
      sel_wake: d_rdata = wake_rdata;
      sel_ram:  d_rdata = ram_rdata;
      default:  d_rdata = 32'd0;
    endcase
  end

  logic unused;
  assign unused = ^{d_re, npu_irq};
endmodule
