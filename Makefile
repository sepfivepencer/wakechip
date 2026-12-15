# WakeChip top-level Makefile. Run `make help`.
TOPS := alu regfile mul_shiftadd mul_booth fifo seq_detect_moore seq_detect_mealy wake_debounce
JOBS ?= auto

.PHONY: help lint test cov area charts clean

help:
	@echo "make lint    - verilator --lint-only -Wall on every block"
	@echo "make test    - randomized cocotb tests with functional coverage"
	@echo "make cov     - tests + Verilator line/toggle/branch coverage report"
	@echo "make area    - Yosys generic-gate size estimate per block"
	@echo "make charts  - redraw docs/img charts from build/results"
	@echo "Options: N_RANDOM=20000 RANDOM_SEED=1 WAVES=1"

lint:
	@for t in $(TOPS); do echo "lint $$t"; verilator --lint-only -Wall --top-module $$t -f rtl/files.f || exit 1; done

test:
	pytest -n $(JOBS) tests/test_stage1.py

cov:
	rm -rf build/sim build/cov_annot
	COV=1 pytest -n $(JOBS) tests/test_stage1.py
	verilator_coverage --write-info build/coverage.info build/sim/*/coverage.dat
	verilator_coverage --annotate build/cov_annot --annotate-min 1 build/sim/*/coverage.dat

area:
	python3 scripts/yosys_area.py

charts:
	python3 scripts/plot_stage1.py

clean:
	rm -rf build
