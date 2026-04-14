`timescale 1ns/1ps
// =============================================================================
// position_manager.sv
// -----------------------------------------------------------------------------
// Two-state FSM that tracks whether we are flat or long.
// Converts level-sensitive buy_signal / sell_signal into single-cycle order
// pulses, and prevents double-buying or selling into an already-open position.
//
//   State FLAT: accepts buy_signal  → go LONG,  emit execute_buy  (1 cycle)
//   State LONG: accepts sell_signal → go FLAT,  emit execute_sell (1 cycle)
//
// If buy_signal and sell_signal are both asserted simultaneously (only
// possible with zero thresholds – a degenerate configuration), sell wins
// to prioritise closing an open position safely.
// =============================================================================
module position_manager (
    input  logic clk,
    input  logic rst_n,

    input  logic buy_signal,
    input  logic sell_signal,

    output logic execute_buy,    // single-cycle pulse: submit buy order
    output logic execute_sell,   // single-cycle pulse: submit sell order
    output logic position_long   // combinational status: 1 = holding long
);
    typedef enum logic { FLAT = 1'b0, LONG = 1'b1 } state_t;
    state_t state;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state        <= FLAT;
            execute_buy  <= 1'b0;
            execute_sell <= 1'b0;
        end else begin
            // Default: deassert pulses
            execute_buy  <= 1'b0;
            execute_sell <= 1'b0;

            unique case (state)
                FLAT: begin
                    if (buy_signal && !sell_signal) begin
                        state       <= LONG;
                        execute_buy <= 1'b1;
                    end
                end

                LONG: begin
                    if (sell_signal) begin
                        state        <= FLAT;
                        execute_sell <= 1'b1;
                    end
                end
            endcase
        end
    end

    assign position_long = (state == LONG);

endmodule
