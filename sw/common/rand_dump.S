# rand_dump.S - used by the random-program test (tests/stage2/random_prog.py).
# Prints x1..x12 and the 64-word data buffer (base in x13) as hex, one word
# per line, then exits with code 0. Uses only x14..x31.
    .section .text
    .globl rand_dump_and_exit
rand_dump_and_exit:
    la   x14, sig
    sw   x1,  0(x14)
    sw   x2,  4(x14)
    sw   x3,  8(x14)
    sw   x4, 12(x14)
    sw   x5, 16(x14)
    sw   x6, 20(x14)
    sw   x7, 24(x14)
    sw   x8, 28(x14)
    sw   x9, 32(x14)
    sw   x10, 36(x14)
    sw   x11, 40(x14)
    sw   x12, 44(x14)
    li   x20, 0x10000000        # UART
    li   x21, 12
    call print_words            # x14 = address, x21 = count
    mv   x14, x13
    li   x21, 64
    call print_words
    li   x20, 0x10000004
    sw   zero, 0(x20)
1:  j    1b

print_words:                    # prints x21 words starting at x14
    beqz x21, 4f
    lw   x22, 0(x14)
    li   x23, 28                # shift amount
2:  srl  x24, x22, x23
    andi x24, x24, 15
    li   x25, 10
    blt  x24, x25, 3f
    addi x24, x24, 39           # 'a' - '0' - 10
3:  addi x24, x24, 48           # '0'
    sw   x24, 0(x20)
    addi x23, x23, -4
    bgez x23, 2b
    li   x24, 10                # newline
    sw   x24, 0(x20)
    addi x14, x14, 4
    addi x21, x21, -1
    j    print_words
4:  ret

    .bss
    .align 4
sig: .space 48
