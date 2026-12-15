// wake_regs.sv - MMIO wrapper around the Stage 1 wake_debounce FSM.
//   0x00 FRAME  W  write {.., hit} -> one frame_valid pulse with frame_hit = bit0
//   0x04 COUNT  R  number of wake pulses so far
// The wake output is the chip's final "wake" pin.
module wake_regs #(
    parameter int HITS = 2,
    parameter int HOLDOFF = 4
) (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        mmio_we,
    input  logic [ 7:0] mmio_addr,
    input  logic [31:0] mmio_wdata,
    output logic [31:0] mmio_rdata,
    output logic        wake
);
  logic fv, fh;
  logic unused;
  assign unused = ^mmio_wdata[31:1];
  logic [31:0] count;
  assign fv = mmio_we && mmio_addr == 8'h00;
  assign fh = mmio_wdata[0];

  wake_debounce #(.HITS(HITS), .HOLDOFF(HOLDOFF)) u_db (
      .clk, .rst_n, .frame_valid(fv), .frame_hit(fh), .wake
  );

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) count <= '0;
    else if (wake) count <= count + 32'd1;
  end

  assign mmio_rdata = (mmio_addr == 8'h04) ? count : 32'd0;
endmodule
