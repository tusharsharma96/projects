`timescale 1ns/1ps
// =============================================================================
// price_window.sv
// -----------------------------------------------------------------------------
// Circular buffer storing the last HORIZON price samples.
//
//   price_now      – most recently received price (combinational)
//   price_horizon  – price received exactly HORIZON ticks ago (combinational)
//   window_full    – asserted once HORIZON ticks have been received
//
// Implementation notes:
//   The buffer maps to block-RAM on most FPGAs.  For small HORIZON values
//   (≤ ~16) the synthesiser will instead infer a shift-register.
//   wr_ptr always points to the next slot to be written; therefore, once the
//   window is full, wr_ptr also points to the oldest (horizon-ago) entry.
// =============================================================================
module price_window #(
    parameter int PRICE_WIDTH = 32,   // unsigned price, e.g. cents
    parameter int HORIZON     = 64    // look-back depth in ticks
) (
    input  logic                    clk,
    input  logic                    rst_n,

    // Price feed – one new sample per asserted valid strobe
    input  logic                    price_valid,
    input  logic [PRICE_WIDTH-1:0]  price_in,

    // Outputs
    output logic                    window_full,   // stays high once asserted
    output logic [PRICE_WIDTH-1:0]  price_now,     // newest entry
    output logic [PRICE_WIDTH-1:0]  price_horizon  // oldest entry (HORIZON ago)
);
    // -----------------------------------------------------------------
    // Local parameters
    // -----------------------------------------------------------------
    localparam int PTR_W = $clog2(HORIZON);

    // -----------------------------------------------------------------
    // Storage
    // -----------------------------------------------------------------
    logic [PRICE_WIDTH-1:0] mem [0:HORIZON-1];

    // Write pointer: next slot to write (= oldest slot once full)
    logic [PTR_W-1:0] wr_ptr;

    // -----------------------------------------------------------------
    // Sequential: write + pointer advance + full flag
    // -----------------------------------------------------------------
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wr_ptr      <= '0;
            window_full <= 1'b0;
        end else if (price_valid) begin
            mem[wr_ptr] <= price_in;

            if (wr_ptr == PTR_W'(HORIZON - 1)) begin
                wr_ptr      <= '0;
                window_full <= 1'b1;   // completed first full wrap
            end else begin
                wr_ptr <= wr_ptr + 1'b1;
            end
        end
    end

    // -----------------------------------------------------------------
    // Combinational reads
    //   newest = slot written on the previous valid tick
    //            = (wr_ptr - 1 + HORIZON) mod HORIZON
    //   oldest = wr_ptr (next to be overwritten)
    // -----------------------------------------------------------------
    wire [PTR_W-1:0] newest_ptr = (wr_ptr == '0) ? PTR_W'(HORIZON-1) : wr_ptr - 1'b1;

    assign price_now     = mem[newest_ptr];
    assign price_horizon = mem[wr_ptr];

endmodule
