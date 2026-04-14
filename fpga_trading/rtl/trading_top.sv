`timescale 1ns/1ps
// =============================================================================
// trading_top.sv  –  Mean-Reversion Equity Trading Engine
// =============================================================================
//
// STRATEGY OVERVIEW
// -----------------
//   Prices are represented as unsigned integers in the smallest currency unit
//   (e.g. US cents: $100.50 → 10050).  Each price_valid strobe advances the
//   HORIZON-deep sliding window by one tick.  Once the window is full the
//   engine continuously monitors:
//
//     delta = price_now − price_horizon_ago     (signed)
//
//     delta ≤ −buy_threshold   →  price has FALLEN  → submit BUY  (mean revert up)
//     delta ≥ +sell_threshold  →  price has RISEN   → submit SELL (mean revert down)
//
//   Position management ensures we are always either flat or long:
//   the engine will not re-buy while long, nor re-sell while flat.
//
// PIPELINE LATENCY
// ----------------
//   price_valid assertion  →  execute_buy / execute_sell :  1 clock cycle
//   At 100 MHz that is 10 ns end-to-end – suitable for co-located strategies.
//
// COMPILE-TIME PARAMETERS
// -----------------------
//   PRICE_WIDTH  – bit width of price words (default 32)
//   HORIZON      – look-back window depth in ticks (default 64)
//
// RUNTIME THRESHOLDS
// ------------------
//   buy_threshold / sell_threshold are input ports so they can be written by
//   a host CPU (e.g. via AXI-Lite register interface) without FPGA re-synthesis.
//
// =============================================================================
module trading_top #(
    parameter int PRICE_WIDTH = 32,
    parameter int HORIZON     = 64
) (
    input  logic                    clk,
    input  logic                    rst_n,

    // -------------------------------------------------------------------------
    // Price feed  (one tick per asserted valid strobe)
    // -------------------------------------------------------------------------
    input  logic                    price_valid,
    input  logic [PRICE_WIDTH-1:0]  price_in,

    // -------------------------------------------------------------------------
    // Runtime-configurable thresholds
    // -------------------------------------------------------------------------
    input  logic [PRICE_WIDTH-1:0]  buy_threshold,   // price drop  (cents) → BUY
    input  logic [PRICE_WIDTH-1:0]  sell_threshold,  // price rise  (cents) → SELL

    // -------------------------------------------------------------------------
    // Order outputs  (single-cycle pulses)
    // -------------------------------------------------------------------------
    output logic                    execute_buy,
    output logic                    execute_sell,

    // -------------------------------------------------------------------------
    // Status / debug
    // -------------------------------------------------------------------------
    output logic                    position_long,   // 1 = currently holding long
    output logic                    window_full,     // 1 = look-back window ready
    output logic [PRICE_WIDTH-1:0]  price_now,       // latest price in window
    output logic [PRICE_WIDTH-1:0]  price_horizon    // price HORIZON ticks ago
);

    logic buy_signal, sell_signal;

    // -------------------------------------------------------------------------
    // Stage 1 – Sliding window price buffer
    // -------------------------------------------------------------------------
    price_window #(
        .PRICE_WIDTH (PRICE_WIDTH),
        .HORIZON     (HORIZON)
    ) u_window (
        .clk           (clk),
        .rst_n         (rst_n),
        .price_valid   (price_valid),
        .price_in      (price_in),
        .window_full   (window_full),
        .price_now     (price_now),
        .price_horizon (price_horizon)
    );

    // -------------------------------------------------------------------------
    // Stage 2 – Delta computation & threshold comparison
    // -------------------------------------------------------------------------
    trend_detector #(
        .PRICE_WIDTH (PRICE_WIDTH)
    ) u_detector (
        .clk            (clk),
        .rst_n          (rst_n),
        .window_full    (window_full),
        .price_now      (price_now),
        .price_horizon  (price_horizon),
        .buy_threshold  (buy_threshold),
        .sell_threshold (sell_threshold),
        .buy_signal     (buy_signal),
        .sell_signal    (sell_signal)
    );

    // -------------------------------------------------------------------------
    // Stage 3 – Position FSM
    // -------------------------------------------------------------------------
    position_manager u_position (
        .clk          (clk),
        .rst_n        (rst_n),
        .buy_signal   (buy_signal),
        .sell_signal  (sell_signal),
        .execute_buy  (execute_buy),
        .execute_sell (execute_sell),
        .position_long(position_long)
    );

endmodule
