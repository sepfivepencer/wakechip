// wake_debounce.sv - turn noisy per-frame wake-word decisions into one clean
// wake pulse. This is the last block before the "wake" output in Stage 4.
//
//   IDLE   : count consecutive positive frames; a negative frame resets it.
//            After HITS positives in a row, go to FIRE.
//   FIRE   : assert wake for exactly one cycle.
//   HOLDOFF: ignore the next HOLDOFF frames so one spoken word does not
//            trigger many times, then return to IDLE.
//
// Frames arrive whenever frame_valid is high; frame_hit is the model's
// yes/no for that frame.
module wake_debounce #(
    parameter int HITS    = 3,
    parameter int HOLDOFF = 8
) (
    input  logic clk,
    input  logic rst_n,
    input  logic frame_valid,
    input  logic frame_hit,
    output logic wake
);
  typedef enum logic [1:0] {IDLE, FIRE, HOLD} state_e;
  state_e state;

  // cnt only counts up to max(HITS, HOLDOFF) - 1. (An earlier version used
  // $clog2(max + 1): toggle coverage showed the top bit never changed.)
  localparam int MAXC = (HITS > HOLDOFF) ? HITS : HOLDOFF;
  localparam int CW = (MAXC > 2) ? $clog2(MAXC) : 1;
  logic [CW-1:0] cnt;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state <= IDLE;
      cnt   <= '0;
    end else begin
      unique case (state)
        IDLE: begin
          if (frame_valid) begin
            if (!frame_hit) cnt <= '0;
            else if (cnt == CW'(HITS - 1)) begin
              cnt   <= '0;
              state <= FIRE;
            end else cnt <= cnt + 1'b1;
          end
        end
        FIRE: state <= HOLD;
        HOLD: begin
          if (frame_valid) begin
            if (cnt == CW'(HOLDOFF - 1)) begin
              cnt   <= '0;
              state <= IDLE;
            end else cnt <= cnt + 1'b1;
          end
        end
        // verilator coverage_off
        default: state <= IDLE;
        // verilator coverage_on
      endcase
    end
  end

  assign wake = (state == FIRE);
endmodule
