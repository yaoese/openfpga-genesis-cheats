// Cheat manager for openFPGA cores that use Kitrinx's MiSTer CODES module.
//
// Receives a cheat file byte by byte (MiSTer .gg format: 16 byte little endian
// records of {flags, address, compare, replace}), keeps every record in RAM, and
// replays the records whose group is enabled into CODES. Replaying again whenever
// the file or the enabled groups change lets each cheat be switched on and off at
// any time from the Pocket menu.
//
// Group number: bits [27:24] of the flags word. Bits [31:24] are cleared before
// a record reaches CODES, and the remaining flags pass through unchanged.

module cheat_manager #(
    parameter MAX_CODES = 64,
    // Clocks to wait after resetting the code table (CODES_RAM clears 2048 entries)
    parameter RESET_WAIT = 2100
) (
    input wire clk,

    // Cheat file bytes. A write to offset 0 starts a new file.
    input wire        wr,
    input wire [27:0] addr,
    input wire [ 7:0] din,

    // Pulse when a new ROM starts loading: forget the previous game's codes
    input wire clear,

    // One enable bit per group, from the Pocket menu
    input wire [15:0] group_en,

    // To CODES
    output reg         gg_reset = 0,
    output reg [128:0] gg_code  = 0,

    // Diagnostics: codes stored from the file, and codes sent to CODES by the last replay
    output wire [7:0] stored_count,
    output reg  [7:0] active_count = 0
);
  localparam INDEX_W = $clog2(MAX_CODES + 1);

  // Record storage
  reg [127:0] mem[MAX_CODES];
  reg [127:0] mem_q;
  reg [INDEX_W-1:0] rd_index = 0;

  reg [119:0] record = 0;
  reg [INDEX_W-1:0] count = 0;

  wire [23:0] wr_index = addr[27:4];
  wire record_done = wr && addr[3:0] == 4'hF && wr_index < MAX_CODES;

  always_ff @(posedge clk) begin
    if (wr) record[addr[3:0]*8+:8] <= din;
    if (record_done) mem[wr_index[INDEX_W-1:0]] <= {din, record};

    mem_q <= mem[rd_index];
  end

  // Replay
  localparam S_IDLE = 3'd0;
  localparam S_RESET = 3'd1;
  localparam S_READ = 3'd2;
  localparam S_WAIT = 3'd3;
  localparam S_CHECK = 3'd4;
  localparam S_GAP = 3'd5;

  reg [2:0] state = S_IDLE;
  reg dirty = 0;
  reg [15:0] prev_group_en = 0;
  reg [INDEX_W-1:0] index = 0;
  reg [11:0] wait_count = 0;
  reg [7:0] active_tmp = 0;

  assign stored_count = 8'(count);

  wire [3:0] group = mem_q[27:24];

  always_ff @(posedge clk) begin
    reg start;
    start = 0;

    prev_group_en <= group_en;
    gg_reset <= 0;

    case (state)
      S_IDLE: begin
        gg_code[128] <= 0;

        if (dirty) begin
          start = 1;
          gg_reset <= 1;
          index <= 0;
          wait_count <= 0;
          active_tmp <= 0;
          state <= S_RESET;
        end
      end
      S_RESET: begin
        wait_count <= wait_count + 1'd1;
        if (wait_count >= RESET_WAIT) state <= S_READ;
      end
      S_READ: begin
        if (index >= count) begin
          active_count <= active_tmp;
          state <= S_IDLE;
        end else begin
          rd_index <= index;
          state <= S_WAIT;
        end
      end
      S_WAIT: state <= S_CHECK;
      S_CHECK: begin
        if (group_en[group]) begin
          // {clock, flags, address, compare, replace}
          gg_code <= {1'b1, 8'h00, mem_q[23:0], mem_q[63:32], mem_q[95:64], mem_q[127:96]};
          active_tmp <= active_tmp + 1'd1;
          state <= S_GAP;
        end else begin
          index <= index + 1'd1;
          state <= S_READ;
        end
      end
      S_GAP: begin
        gg_code[128] <= 0;
        index <= index + 1'd1;
        state <= S_READ;
      end
      default: state <= S_IDLE;
    endcase

    // A new file clears the stored records
    if (clear || (wr && addr == 0)) count <= 0;
    else if (record_done) count <= wr_index[INDEX_W-1:0] + 1'd1;

    dirty <= (dirty && !start) || record_done || clear || (wr && addr == 0) || group_en != prev_group_en;
  end
endmodule
