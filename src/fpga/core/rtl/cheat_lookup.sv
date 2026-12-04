// Block RAM cheat code table for the 16 bit 68000 bus (replaces Kitrinx's CODES).
//
// CODES compares the bus address against every code in parallel, which costs a lot of
// logic per code. Here each code sits in a direct-mapped table indexed by the low word
// address bits, so the lookup is one RAM read whatever the number of codes.
//
// The table output is one clock behind addr_in. The 68000 address is stable for many
// clocks before the data bus is sampled, and the full stored address is compared against
// the live addr_in, so a stale entry never matches.
//
// Codes use the MiSTer layout {clock, flags, address, compare, replace}. Flags bit 0 is
// "compare", bit 1 is "8 bit code": an 8 bit code only replaces the byte at its address
// (68000 is big endian, so an even address is the upper byte).
//
// Two codes in the same table slot (same low INDEX_W word address bits) cannot both be
// active; the later one wins. The PC tool avoids selecting such pairs.
//
// After reset the table is cleared one entry per clock (2^INDEX_W clocks). Codes clocked
// in during the clear are ignored, so the loader must wait.

module CODES_RAM (
    input clk,
    input reset,
    input enable,
    output reg available = 0,
    input [128:0] code,
    input [23:0] addr_in,
    input [15:0] data_in,
    output [15:0] data_out
);
  parameter INDEX_W = 10;

  localparam ENTRY_W = 1 + 1 + 1 + 24 + 16 + 16;

  // Entry: {valid, 8 bit, compare enable, address, compare, replace}
  reg [ENTRY_W-1:0] table_ram[2**INDEX_W];
  reg [ENTRY_W-1:0] q;

  reg clearing = 1;
  reg [INDEX_W-1:0] clear_index = 0;
  reg code_change = 0;

  wire [23:0] code_addr = code[64+:24];
  wire [15:0] code_compare = code[32+:16];
  wire [15:0] code_data = code[0+:16];
  wire code_comp_f = code[96];
  wire code_byte = code[97];
  wire new_code = code[128] && ~code_change;

  reg wr_en;
  reg [INDEX_W-1:0] wr_index;
  reg [ENTRY_W-1:0] wr_data;

  always_comb begin
    wr_en = 0;
    wr_index = clear_index;
    wr_data = '0;

    if (clearing) begin
      wr_en = 1;
    end else if (new_code) begin
      wr_en = 1;
      wr_index = code_addr[INDEX_W:1];
      wr_data = {1'b1, code_byte, code_comp_f, code_addr, code_compare, code_data};
    end
  end

  always_ff @(posedge clk) begin
    if (wr_en) table_ram[wr_index] <= wr_data;
    q <= table_ram[addr_in[INDEX_W:1]];
  end

  always_ff @(posedge clk) begin
    code_change <= code[128];

    if (reset) begin
      clearing <= 1;
      clear_index <= 0;
      available <= 0;
    end else if (clearing) begin
      clear_index <= clear_index + 1'd1;
      if (&clear_index) clearing <= 0;
    end else if (new_code) begin
      available <= 1;
    end
  end

  wire q_valid = q[ENTRY_W-1];
  wire q_byte = q[ENTRY_W-2];
  wire q_comp_f = q[ENTRY_W-3];
  wire [23:0] q_addr = q[32+:24];
  wire [15:0] q_compare = q[16+:16];
  wire [15:0] q_data = q[0+:16];

  wire upper = ~q_addr[0];  // even byte address = D15..D8
  wire [7:0] cur_byte = upper ? data_in[15:8] : data_in[7:0];

  wire compare_ok = !q_comp_f || (q_byte ? cur_byte == q_compare[7:0] : data_in == q_compare);

  wire hit = enable && !clearing && q_valid && q_addr[23:1] == addr_in[23:1] && compare_ok;

  assign data_out = !hit ? data_in :
                    !q_byte ? q_data :
                    upper ? {q_data[7:0], data_in[7:0]} : {data_in[15:8], q_data[7:0]};
endmodule
