// cla_adder.sv - 32-bit carry-lookahead adder.
//
// Inside each 4-bit block every carry is computed directly from the block's
// generate (g = a & b) and propagate (p = a ^ b) bits, so no carry ripples
// bit by bit. Each block also reports a group generate G and group propagate
// P, and the block carries are chained: c[k+1] = G[k] | P[k] & c[k].
// A ripple-carry adder has a 32-step carry chain; this one has 8 block steps.
module cla_adder #(
    parameter int WIDTH = 32  // must be a multiple of 4
) (
    input  logic [WIDTH-1:0] a,
    input  logic [WIDTH-1:0] b,
    input  logic             cin,
    output logic [WIDTH-1:0] sum,
    output logic             cout
);
  localparam int NBLK = WIDTH / 4;

  // split_var tells Verilator to treat each bit separately; otherwise it
  // sees bc[k+1] depending on bc[k] as a fake combinational loop.
  logic [NBLK:0] bc  /* verilator split_var */;  // carry into each block
  assign bc[0] = cin;

  for (genvar k = 0; k < NBLK; k++) begin : g_blk
    logic [3:0] g, p;
    logic       c0, c1, c2, c3;  // carry into bit 0..3 of this block
    logic       grp_g, grp_p;

    assign g = a[4*k+:4] & b[4*k+:4];
    assign p = a[4*k+:4] ^ b[4*k+:4];

    // Lookahead equations, written out so you can see them. Each carry
    // depends only on g, p and the block's carry-in: no ripple inside.
    assign c0 = bc[k];
    assign c1 = g[0] | (p[0] & c0);
    assign c2 = g[1] | (p[1] & g[0]) | (p[1] & p[0] & c0);
    assign c3 = g[2] | (p[2] & g[1]) | (p[2] & p[1] & g[0]) | (p[2] & p[1] & p[0] & c0);
    assign grp_g = g[3] | (p[3] & g[2]) | (p[3] & p[2] & g[1]) | (p[3] & p[2] & p[1] & g[0]);
    assign grp_p = &p;

    assign sum[4*k+:4] = p ^ {c3, c2, c1, c0};
    assign bc[k+1] = grp_g | (grp_p & c0);
  end

  assign cout = bc[NBLK];
endmodule
