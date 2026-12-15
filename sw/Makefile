# Cross-compile riscv-tests and C programs for WakeChip.
# Output: ../build/sw/<name>.{elf,hex,dis}
CROSS   ?= riscv64-unknown-elf-
CC      := $(CROSS)gcc
OBJCOPY := $(CROSS)objcopy
OBJDUMP := $(CROSS)objdump
OUT     := ../build/sw
RT      := ../third_party/riscv-tests/isa

# fence_i needs self-modifying code + I-cache flush; ma_data needs misaligned
# access traps. Neither applies to WakeChip (no caches, no traps).
UI_SKIP := fence_i ma_data
UI := $(filter-out $(UI_SKIP),$(basename $(notdir $(wildcard $(RT)/rv32ui/*.S))))
UM := $(basename $(notdir $(wildcard $(RT)/rv32um/*.S)))

TEST_HEX := $(addprefix $(OUT)/rv32ui-,$(addsuffix .hex,$(UI))) \
            $(addprefix $(OUT)/rv32um-,$(addsuffix .hex,$(UM)))

PROGS := $(notdir $(wildcard programs/*))
PROG_HEX_I  := $(addprefix $(OUT)/,$(addsuffix -rv32i.hex,$(PROGS)))
PROG_HEX_IM := $(addprefix $(OUT)/,$(addsuffix -rv32im.hex,$(PROGS)))

TFLAGS := -march=rv32im_zicsr -mabi=ilp32 -nostdlib -nostartfiles -static -Wl,--no-warn-rwx-segments \
          -Iriscv-tests/env -I$(RT)/macros/scalar -Tcommon/link.ld
CFLAGS := -mabi=ilp32 -O2 -Ikws -ffreestanding -fno-builtin -nostdlib -nostartfiles \
          -static -Icommon -Tcommon/link.ld -Wall -Wextra -Wl,--no-warn-rwx-segments

.PHONY: all tests programs
.SECONDARY:
all: tests programs
tests: $(TEST_HEX)
programs: $(PROG_HEX_I) $(PROG_HEX_IM)

$(OUT)/rv32ui-%.elf: $(RT)/rv32ui/%.S riscv-tests/env/riscv_test.h | $(OUT)
	$(CC) $(TFLAGS) -o $@ $<
$(OUT)/rv32um-%.elf: $(RT)/rv32um/%.S riscv-tests/env/riscv_test.h | $(OUT)
	$(CC) $(TFLAGS) -o $@ $<

# Each program is built twice: RV32I (for the single-cycle core; gcc calls
# libgcc's software multiply) and RV32IM (hardware mul/div, pipelined core).
.SECONDEXPANSION:
$(OUT)/%-rv32i.elf: $$(wildcard programs/%/*.c) $$(wildcard programs/%/*.h) $(wildcard kws/*) common/crt0.S common/wakechip.h | $(OUT)
	$(CC) -march=rv32i_zicsr $(CFLAGS) -Iprograms/$* -o $@ common/crt0.S $(filter programs/%.c,$^) -lgcc
$(OUT)/%-rv32im.elf: $$(wildcard programs/%/*.c) $$(wildcard programs/%/*.h) $(wildcard kws/*) common/crt0.S common/wakechip.h | $(OUT)
	$(CC) -march=rv32im_zicsr $(CFLAGS) -Iprograms/$* -o $@ common/crt0.S $(filter programs/%.c,$^) -lgcc

%.hex: %.elf
	$(OBJCOPY) -O binary $< $*.bin
	python3 common/bin2hex.py $*.bin $@
	$(OBJDUMP) -d $< > $*.dis

$(OUT):
	mkdir -p $@
