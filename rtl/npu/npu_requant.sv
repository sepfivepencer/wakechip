// npu_requant.sv - int32 accumulator -> int8 activation (fixed-point).
//
//   v = acc + bias
//   y = saturate_int8( round( v * mult / 2^shift ) ), then optional ReLU
//
// Neural-net layers are trained in float; the int8 version replaces the float
// scale with an integer multiplier and a right shift (scale ~= mult / 2^shift).
// "round" adds half an LSB before the arithmetic shift. Saturation clamps to
// [-128, 127] instead of letting the value wrap around.
module npu_requant (
    input  logic signed [31:0] v,
    input  logic signed [31:0] mult,
    input  logic        [5:0]  shift,  // 0..63
    input  logic               relu,
    output logic signed [7:0]  y
);
  logic signed [63:0] prod, rounded, shifted;
  assign prod = 64'(v) * 64'(mult);
  assign rounded = (shift == 0) ? prod : prod + (64'sd1 <<< (shift - 6'd1));
  assign shifted = rounded >>> shift;

  always_comb begin
    if (relu && shifted < 0) y = 8'sd0;
    else if (shifted > 64'sd127) y = 8'sd127;
    else if (shifted < -64'sd128) y = -8'sd128;
    else y = shifted[7:0];
  end
endmodule
