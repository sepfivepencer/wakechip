// WakeChip test environment for the official riscv-tests.
//
// The upstream "p" environment needs machine-mode CSRs, traps and a tohost
// handshake with a host. Like PicoRV32 does, we replace those macros with a
// tiny bare-metal version: start at address 0, report pass/fail by storing
// to the simulator's EXIT register. The test bodies (isa/rv32u*/*.S) and
// their macros are used unchanged.
#ifndef _ENV_WAKECHIP_H
#define _ENV_WAKECHIP_H

#define EXIT_ADDR 0x10000004

#define RVTEST_RV32U
#define RVTEST_RV64U RVTEST_RV32U
#define TESTNUM gp

#define RVTEST_CODE_BEGIN       \
        .section .text.init;    \
        .align 6;               \
        .globl _start;          \
_start:                         \
        li gp, 0;

#define RVTEST_CODE_END         \
        unimp

#define RVTEST_PASS             \
        fence;                  \
        li t0, EXIT_ADDR;       \
        sw zero, 0(t0);         \
1:      j 1b;

#define RVTEST_FAIL             \
        fence;                  \
        slli t1, TESTNUM, 1;    \
        ori t1, t1, 1;          \
        li t0, EXIT_ADDR;       \
        sw t1, 0(t0);           \
1:      j 1b;

#define EXTRA_DATA
#define RVTEST_DATA_BEGIN EXTRA_DATA .align 4; .global begin_signature; begin_signature:
#define RVTEST_DATA_END .align 4; .global end_signature; end_signature:

#endif
