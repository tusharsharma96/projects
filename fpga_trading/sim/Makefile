# =============================================================================
# Makefile – Icarus Verilog simulation for FPGA trading engine
# =============================================================================
# Requirements:
#   - iverilog  (Icarus Verilog, https://github.com/steveicarus/iverilog)
#   - vvp       (Icarus runtime, bundled with iverilog)
#   - gtkwave   (optional, for waveform viewing)
#
# Targets:
#   make sim    – compile + run simulation (default)
#   make waves  – open VCD in GTKWave after sim
#   make lint   – run Verilator lint-only check
#   make clean  – remove generated artefacts
# =============================================================================

RTL_DIR := ../rtl
TB_DIR  := ../tb
SIM_DIR := .

SRCS := \
    $(RTL_DIR)/price_window.sv      \
    $(RTL_DIR)/trend_detector.sv    \
    $(RTL_DIR)/position_manager.sv  \
    $(RTL_DIR)/trading_top.sv       \
    $(TB_DIR)/trading_top_tb.sv

IVERILOG_FLAGS := -g2012 -Wall -Wno-timescale
SIM_BIN        := $(SIM_DIR)/sim_out
VCD_FILE       := $(SIM_DIR)/waves.vcd

# -----------------------------------------------------------------------
.PHONY: all sim waves lint clean

all: sim

sim: $(SIM_BIN)
	vvp $(SIM_BIN)

$(SIM_BIN): $(SRCS)
	iverilog $(IVERILOG_FLAGS) -o $(SIM_BIN) $(SRCS)

waves: sim
	gtkwave $(VCD_FILE) &

lint:
	verilator --lint-only -sv --top-module trading_top \
	    $(RTL_DIR)/price_window.sv      \
	    $(RTL_DIR)/trend_detector.sv    \
	    $(RTL_DIR)/position_manager.sv  \
	    $(RTL_DIR)/trading_top.sv

clean:
	rm -f $(SIM_BIN) $(VCD_FILE)
