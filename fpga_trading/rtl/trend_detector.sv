`timescale 1ns/1ps
// =============================================================================
// trend_detector.sv
// -----------------------------------------------------------------------------
// Computes the signed price delta over the horizon window and generates
// buy / sell signals based on configurable thresholds.
//
// Strategy rules (mean-reversion):
//   delta = (signed) price_now − price_horizon
//
//   delta ≤ −buy_threshold   →  buy_signal   (price fell → expect reversion up)
//   delta ≥ +sell_threshold  →  sell_signal  (price rose → expect reversion down)
//
// Signals are asserted combinationally every cycle the condition holds.
// The position_manager downstream converts the first rising edge in each
// state into a single-cycle order pulse.
//
// Note: both signals are suppressed until window_full is asserted so that
// the very first (incomplete) window never triggers a spurious order.
// =============================================================================
module trend_detector #(
    parameter int PRICE_WIDTH = 32
) (
    // Clocking – module is combinational but kept clock-gated for pipelining
    input  logic                    clk,
    input  logic                    rst_n,

    // From price_window
    input  logic                    window_full,
    input  logic [PRICE_WIDTH-1:0]  price_now,
    input  logic [PRICE_WIDTH-1:0]  price_horizon,

    // Runtime-configurable thresholds (unsigned, same units as price)
    input  logic [PRICE_WIDTH-1:0]  buy_threshold,
    input  logic [PRICE_WIDTH-1:0]  sell_threshold,

    // Signals to position_manager
    output logic                    buy_signal,
    output logic                    sell_signal
);
    // -----------------------------------------------------------------
    // Signed delta: extend by 1 bit to avoid overflow on subtraction
    // -----------------------------------------------------------------
    logic signed [PRICE_WIDTH:0] delta;

    always_comb begin
        delta = $signed({1'b0, price_now}) - $signed({1'b0, price_horizon});

        // Suppress all signals until we have a full window
        if (!window_full) begin
            buy_signal  = 1'b0;
            sell_signal = 1'b0;
        end else begin
            buy_signal  = (delta <= -$signed({1'b0, buy_threshold}));
            sell_signal = (delta >=  $signed({1'b0, sell_threshold}));
        end
    end

    // Unused but kept for potential pipeline register insertion
    // synthesis translate_off
    initial begin
        assert (PRICE_WIDTH >= 2) else $fatal(1, "PRICE_WIDTH must be ≥ 2");
    end
    // synthesis translate_on

endmodule
