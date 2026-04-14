# =============================================================================
# trading.xdc  –  Xilinx FPGA Constraints for Mean-Reversion Trading Engine
# Target: Xilinx Artix-7 / Kintex-7 / UltraScale family
# =============================================================================

# -----------------------------------------------------------------------------
# Primary clock
# 100 MHz on standard dev boards (e.g. Digilent Arty A7, Nexys Video)
# Adjust period to match your board's oscillator
# -----------------------------------------------------------------------------
create_clock -period 10.000 -name sys_clk [get_ports clk]

# For 200 MHz (e.g. Kintex-7, 5 ns period):
# create_clock -period 5.000 -name sys_clk [get_ports clk]

# -----------------------------------------------------------------------------
# Input delays  (assume data is registered on the source side)
# -----------------------------------------------------------------------------
set_input_delay -clock sys_clk -max 2.0 [get_ports {price_valid}]
set_input_delay -clock sys_clk -min 0.5 [get_ports {price_valid}]

set_input_delay -clock sys_clk -max 2.0 [get_ports {price_in[*]}]
set_input_delay -clock sys_clk -min 0.5 [get_ports {price_in[*]}]

# Thresholds are quasi-static (written once at startup, not every cycle)
set_input_delay -clock sys_clk -max 2.0 [get_ports {buy_threshold[*]}]
set_input_delay -clock sys_clk -max 2.0 [get_ports {sell_threshold[*]}]

set_input_delay -clock sys_clk -max 2.0 [get_ports rst_n]

# -----------------------------------------------------------------------------
# Output delays  (order outputs go to downstream gateway / order router)
# -----------------------------------------------------------------------------
set_output_delay -clock sys_clk -max 2.0 [get_ports {execute_buy}]
set_output_delay -clock sys_clk -max 2.0 [get_ports {execute_sell}]
set_output_delay -clock sys_clk -max 2.0 [get_ports {position_long}]
set_output_delay -clock sys_clk -max 2.0 [get_ports {window_full}]
set_output_delay -clock sys_clk -max 2.0 [get_ports {price_now[*]}]
set_output_delay -clock sys_clk -max 2.0 [get_ports {price_horizon[*]}]

# -----------------------------------------------------------------------------
# Timing exceptions
# -----------------------------------------------------------------------------
# Thresholds are written once at startup – treat as false paths for timing
set_false_path -from [get_ports {buy_threshold[*] sell_threshold[*]}]

# Active-low async reset is a false path for timing analysis
set_false_path -from [get_ports rst_n]

# -----------------------------------------------------------------------------
# BRAM placement hint (optional – let P&R decide by default)
# Uncomment to force price window memory into RAMB36 primitives
# -----------------------------------------------------------------------------
# set_property RAM_STYLE BLOCK [get_cells {u_window/mem_reg*}]

# -----------------------------------------------------------------------------
# Floorplan / clock region (example for Artix-7 XC7A100T)
# Adjust to your exact part and board layout
# -----------------------------------------------------------------------------
# create_pblock pblock_trading
# add_cells_to_pblock [get_pblocks pblock_trading] [get_cells {u_window u_detector u_position}]
# resize_pblock [get_pblocks pblock_trading] -add {CLOCKREGION_X0Y1:CLOCKREGION_X1Y1}
