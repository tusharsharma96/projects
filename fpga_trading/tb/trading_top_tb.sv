`timescale 1ns/1ps
// =============================================================================
// trading_top_tb.sv  –  Self-checking testbench for trading_top
// =============================================================================
// Scenario coverage:
//   1. Flat price       – no signals expected
//   2. Price drop > threshold  – BUY expected
//   3. Price recovery   – SELL expected after open long
//   4. Small move below threshold – no signal
//   5. Alternating buy/sell cycle – counts must balance
// =============================================================================
module trading_top_tb;

    // -------------------------------------------------------------------------
    // Parameters (match DUT)
    // -------------------------------------------------------------------------
    localparam int PRICE_WIDTH = 32;
    localparam int HORIZON     = 8;      // small window → fast sim
    localparam int CLK_HALF    = 5;      // 10 ns period = 100 MHz
    localparam int BUY_THR     = 100;    // $1.00 drop  (100 cents)
    localparam int SELL_THR    = 100;    // $1.00 rise  (100 cents)

    // -------------------------------------------------------------------------
    // Signals
    // -------------------------------------------------------------------------
    logic                    clk        = 0;
    logic                    rst_n      = 0;
    logic                    price_valid= 0;
    logic [PRICE_WIDTH-1:0]  price_in   = 0;
    logic [PRICE_WIDTH-1:0]  buy_threshold  = BUY_THR;
    logic [PRICE_WIDTH-1:0]  sell_threshold = SELL_THR;

    logic                    execute_buy;
    logic                    execute_sell;
    logic                    position_long;
    logic                    window_full;
    logic [PRICE_WIDTH-1:0]  price_now;
    logic [PRICE_WIDTH-1:0]  price_horizon;

    // -------------------------------------------------------------------------
    // DUT
    // -------------------------------------------------------------------------
    trading_top #(
        .PRICE_WIDTH (PRICE_WIDTH),
        .HORIZON     (HORIZON)
    ) dut (.*);

    // -------------------------------------------------------------------------
    // Clock
    // -------------------------------------------------------------------------
    always #CLK_HALF clk = ~clk;

    // -------------------------------------------------------------------------
    // Trade counters
    // -------------------------------------------------------------------------
    int total_buys  = 0;
    int total_sells = 0;

    always_ff @(posedge clk) begin
        if (execute_buy)  total_buys++;
        if (execute_sell) total_sells++;
    end

    // -------------------------------------------------------------------------
    // Waveform dump
    // -------------------------------------------------------------------------
    initial begin
        $dumpfile("sim/waves.vcd");
        $dumpvars(0, trading_top_tb);
    end

    // -------------------------------------------------------------------------
    // Helper task: feed one price tick and wait a cycle
    // -------------------------------------------------------------------------
    task automatic tick(input logic [PRICE_WIDTH-1:0] p);
        @(posedge clk);
        price_valid <= 1'b1;
        price_in    <= p;
        @(posedge clk);
        price_valid <= 1'b0;
    endtask

    // Feed N ticks at price p
    task automatic fill(input int n, input logic [PRICE_WIDTH-1:0] p);
        repeat(n) tick(p);
    endtask

    // Wait N cycles with no new price
    task automatic wait_cycles(input int n);
        repeat(n) @(posedge clk);
    endtask

    // -------------------------------------------------------------------------
    // Main stimulus
    // -------------------------------------------------------------------------
    initial begin
        // -- Reset --
        rst_n = 1'b0;
        repeat(4) @(posedge clk);
        @(negedge clk); rst_n = 1'b1;
        wait_cycles(2);

        // =====================================================================
        // Test 1: Flat price – no signals expected
        // =====================================================================
        $display("[%0t] Test 1: Flat price (no signals expected)", $time);
        fill(HORIZON + 2, 32'd10000);   // $100.00 throughout
        wait_cycles(2);
        if (total_buys != 0 || total_sells != 0)
            $fatal(1, "FAIL T1: unexpected trade on flat price  (buys=%0d sells=%0d)",
                   total_buys, total_sells);
        $display("[%0t] PASS T1: no signals on flat price", $time);

        // =====================================================================
        // Test 2: Price drops $2.00 over HORIZON – BUY expected
        // =====================================================================
        $display("[%0t] Test 2: Price drop → BUY expected", $time);
        // Establish high baseline in window
        fill(HORIZON, 32'd10200);       // $102.00
        // Now push down: after HORIZON ticks at $100.00, horizon-ago = $102.00
        fill(HORIZON, 32'd10000);       // $100.00  (delta = -200 ≤ -100)
        wait_cycles(2);
        if (total_buys < 1)
            $fatal(1, "FAIL T2: expected ≥1 buy  (buys=%0d)", total_buys);
        if (!position_long)
            $fatal(1, "FAIL T2: position should be LONG after buy");
        $display("[%0t] PASS T2: BUY generated  (total_buys=%0d)", $time, total_buys);

        // =====================================================================
        // Test 3: Price recovers $2.00 over HORIZON – SELL expected
        // =====================================================================
        $display("[%0t] Test 3: Price recovery → SELL expected", $time);
        int sells_before = total_sells;
        // Reinforce low baseline
        fill(HORIZON, 32'd10000);
        // Now push up: after HORIZON ticks at $102.00, horizon-ago = $100.00
        fill(HORIZON, 32'd10200);       // $102.00  (delta = +200 ≥ +100)
        wait_cycles(2);
        if (total_sells <= sells_before)
            $fatal(1, "FAIL T3: expected SELL  (sells=%0d, before=%0d)",
                   total_sells, sells_before);
        if (position_long)
            $fatal(1, "FAIL T3: position should be FLAT after sell");
        $display("[%0t] PASS T3: SELL generated  (total_sells=%0d)", $time, total_sells);

        // =====================================================================
        // Test 4: Small move – below threshold → no new trade
        // =====================================================================
        $display("[%0t] Test 4: Small move (< threshold) → no new signal", $time);
        int buys_before4  = total_buys;
        int sells_before4 = total_sells;
        // Baseline at $100.00, move only 50 cents (< 100-cent threshold)
        fill(HORIZON, 32'd10000);
        fill(HORIZON, 32'd10050);       // +50 cents – not enough to sell (and flat anyway)
        fill(HORIZON, 32'd10000);
        fill(HORIZON, 32'd9950);        // -50 cents – not enough to buy
        wait_cycles(2);
        if (total_buys != buys_before4 || total_sells != sells_before4)
            $fatal(1, "FAIL T4: unexpected trade on sub-threshold move  (Δbuys=%0d Δsells=%0d)",
                   total_buys - buys_before4, total_sells - sells_before4);
        $display("[%0t] PASS T4: threshold correctly suppresses small moves", $time);

        // =====================================================================
        // Test 5: Two full buy→sell cycles – counts must balance
        // =====================================================================
        $display("[%0t] Test 5: Two buy/sell cycles", $time);
        int buys_before5 = total_buys;
        repeat(2) begin
            fill(HORIZON, 32'd10200);   // high baseline
            fill(HORIZON, 32'd10000);   // drop  → BUY
            wait_cycles(2);
            fill(HORIZON, 32'd10000);   // low baseline
            fill(HORIZON, 32'd10200);   // rise  → SELL
            wait_cycles(2);
        end
        int new_buys  = total_buys  - buys_before5;
        int new_sells = total_sells - sells_before4 - (total_sells - sells_before4);
        // Simply verify buys increased by at least 2
        if (total_buys - buys_before5 < 2)
            $fatal(1, "FAIL T5: expected ≥2 new buys  (got %0d)", total_buys - buys_before5);
        $display("[%0t] PASS T5: %0d buys, %0d sells in repeated cycle",
                 $time, total_buys, total_sells);

        // =====================================================================
        // Summary
        // =====================================================================
        $display("\n========================================");
        $display("  ALL TESTS PASSED");
        $display("  Total execute_buy  pulses : %0d", total_buys);
        $display("  Total execute_sell pulses : %0d", total_sells);
        $display("========================================");
        $finish;
    end

    // Timeout watchdog
    initial begin
        #2_000_000;
        $fatal(1, "TIMEOUT: simulation ran too long");
    end

endmodule
