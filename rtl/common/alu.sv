// alu.sv - RV32I ALU.
// ADD/SUB/SLT/SLTU all share one carry-lookahead adder:
//   SUB computes a + ~b + 1 (two's complement negation of b).
//   SLTU: a < b (unsigned) exactly when a - b needs a borrow, i.e. cout == 0.
//   SLT:  a < b (signed) when the sign of a - b is 1, unless the subtraction
//         overflowed, in which case the sign bit is wrong and we flip it.
module alu (
    input  logic    [31:0] a,
    input  logic    [31:0] b,
    input  logic    [ 3:0] op,     // wakechip_pkg::ALU_*
    output logic    [31:0] y,
    output logic           zero  // y == 0, used later for branches
);
  logic        is_sub;
  logic [31:0] b_add, sum;
  logic        cout, overflow, lt_s, lt_u;
  logic [4:0]  shamt;

  // Every op except ADD uses the subtractor result or ignores it.
  assign is_sub = (op != wakechip_pkg::ALU_ADD);
  assign b_add  = is_sub ? ~b : b;

  cla_adder #(.WIDTH(32)) u_add (
      .a   (a),
      .b   (b_add),
      .cin (is_sub),
      .sum (sum),
      .cout(cout)
  );

  // Signed overflow of a - b: operands have different signs and the result
  // sign differs from a.
  assign overflow = (a[31] ^ b[31]) & (sum[31] ^ a[31]);
  assign lt_s     = sum[31] ^ overflow;
  assign lt_u     = ~cout;
  assign shamt    = b[4:0];

  always_comb begin
    unique case (op)
      wakechip_pkg::ALU_ADD, wakechip_pkg::ALU_SUB: y = sum;
      wakechip_pkg::ALU_SLL:          y = a << shamt;
      wakechip_pkg::ALU_SLT:          y = {31'b0, lt_s};
      wakechip_pkg::ALU_SLTU:         y = {31'b0, lt_u};
      wakechip_pkg::ALU_XOR:          y = a ^ b;
      wakechip_pkg::ALU_SRL:          y = a >> shamt;
      wakechip_pkg::ALU_SRA:          y = $unsigned($signed(a) >>> shamt);
      wakechip_pkg::ALU_OR:           y = a | b;
      wakechip_pkg::ALU_AND:          y = a & b;
      // verilator coverage_off
      default:          y = 32'b0;
      // verilator coverage_on
    endcase
  end

  assign zero = (y == 32'b0);
endmodule
