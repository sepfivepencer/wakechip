# WakeChip top-level Makefile. Run `make help`.
TOPS := alu regfile mul_shiftadd mul_booth fifo seq_detect_moore seq_detect_mealy wake_debounce
JOBS ?= auto

.PHONY: help lint test cov area charts clean sw sims test2 cycles2 test3 test4 cycles4 asic stage5

help:
	@echo "make lint    - verilator --lint-only -Wall on every block"
	@echo "make test    - randomized cocotb tests with functional coverage"
	@echo "make cov     - tests + Verilator line/toggle/branch coverage report"
	@echo "make area    - Yosys generic-gate size estimate per block"
	@echo "make charts  - redraw docs/img charts from build/results"
	@echo "make sw      - cross-compile riscv-tests + C programs (build/sw)"
	@echo "make sims    - build Verilator SoC sims: single, pipe, pipe-booth"
	@echo "make test2   - riscv-tests, C programs, random differential tests"
	@echo "make cycles2 - Stage 2 cycle-count table + chart"
	@echo "make test3   - NPU bit-exact test vs NumPy"
	@echo "make test4   - wake-word inference on the SoC (CPU and NPU)"
	@echo "make cycles4 - Stage 4 CPU vs NPU cycle table + chart"
	@echo "make asic    - OpenLane + sky130 PnR of core_pipe_base, core_pipe, npu_array (Docker, ~1-2 h)"
	@echo "make stage5  - Stage 5 metrics, results page and charts from the PnR runs"
	@echo "Options: N_RANDOM=20000 RANDOM_SEED=1 WAVES=1 RAND_N=200"

CORE_TOPS := core_single core_pipe

lint:
	@for t in $(TOPS); do echo "lint $$t"; verilator --lint-only -Wall --top-module $$t -f rtl/files.f || exit 1; done
	verilator --lint-only -Wall --top-module npu -f rtl/npu.f
	verilator --lint-only -Wall --top-module wakechip_soc -f rtl/files.f -f rtl/core.f -f rtl/npu.f -f rtl/soc_top.f
	@for t in $(CORE_TOPS); do echo "lint $$t"; verilator --lint-only -Wall --top-module $$t -f rtl/files.f -f rtl/core.f || exit 1; done

sw:
	$(MAKE) -C sw -j4

sims:
	scripts/build_sim.sh single
	scripts/build_sim.sh pipe
	scripts/build_sim.sh pipe-booth
	scripts/build_sim.sh soc

test2: sw sims
	pytest -n $(JOBS) tests/test_stage2.py

test3:
	pytest tests/test_stage3.py

test4: sw sims
	pytest -n $(JOBS) tests/test_stage4.py

cycles4: sw sims
	python3 scripts/stage4_cycles.py

cycles2: sw sims
	python3 scripts/stage2_cycles.py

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

asic:
	scripts/openlane.sh core_pipe_base base
	scripts/openlane.sh core_pipe opt
	scripts/openlane.sh npu_array run

stage5: sims
	scripts/build_sim.sh pipe-mul1
	scripts/build_sim.sh soc-mul1
	python3 scripts/yosys_area.py --big
	python3 scripts/asic_metrics.py asic/core_pipe_base/runs/base asic/core_pipe/runs/opt asic/npu_array/runs/run
	python3 scripts/stage5_report.py
	python3 asic/scripts/render_gds.py asic/core_pipe/runs/opt/results/final/gds/core_pipe.gds docs/img/layout_core_pipe.png 1200
