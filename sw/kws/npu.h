// npu.h - driver for the WakeChip NPU (see rtl/npu/npu.sv for the registers).
#pragma once
#include <stdint.h>

#define NPU_BASE 0x20000000u
#define NPU_REG(off) (*(volatile uint32_t *)(NPU_BASE + (off)))
#define NPU_CTRL      NPU_REG(0x00)
#define NPU_STATUS    NPU_REG(0x04)
#define NPU_A_ADDR    NPU_REG(0x08)
#define NPU_A_STRIDE  NPU_REG(0x0C)
#define NPU_W_ADDR    NPU_REG(0x10)
#define NPU_W_STRIDE  NPU_REG(0x14)
#define NPU_C_ADDR    NPU_REG(0x18)
#define NPU_C_STRIDE  NPU_REG(0x1C)
#define NPU_M         NPU_REG(0x20)
#define NPU_K         NPU_REG(0x24)
#define NPU_BIAS_ADDR NPU_REG(0x28)
#define NPU_QMULT     NPU_REG(0x2C)
#define NPU_QSHIFT    NPU_REG(0x30)
#define NPU_CYCLES    NPU_REG(0x34)

#define NPU_START    (1u << 0)
#define NPU_LOAD_A   (1u << 1)
#define NPU_OUT_INT8 (1u << 2)
#define NPU_RELU     (1u << 3)
#define NPU_USE_BIAS (1u << 4)

#define WAKE_FRAME (*(volatile uint32_t *)0x30000000u)
#define WAKE_COUNT (*(volatile uint32_t *)0x30000004u)
