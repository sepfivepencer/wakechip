# Stage 2 cycle counts

| program | core | cycles | instructions | CPI | load-use stalls | taken branches/jumps (x2 bubbles) | mul/div stall cycles |
|---|---|---:|---:|---:|---:|---:|---:|
| fib | single-cycle RV32I | 219,783 | 219,783 | 1.00 | 0 | 0 | 0 |
| fib | 5-stage RV32IM (1-cycle mul) | 248,513 | 217,349 | 1.14 | 28 | 15,006 | 1,120 |
| fib | 5-stage RV32IM (Booth mul) | 248,513 | 217,349 | 1.14 | 28 | 15,006 | 1,120 |
| qsort | single-cycle RV32I | 143,277 | 143,277 | 1.00 | 0 | 0 | 0 |
| qsort | 5-stage RV32IM (1-cycle mul) | 168,101 | 129,082 | 1.30 | 27 | 18,260 | 2,468 |
| qsort | 5-stage RV32IM (Booth mul) | 186,533 | 129,082 | 1.45 | 27 | 18,260 | 20,900 |
| matmul | single-cycle RV32I | 995,169 | 995,169 | 1.00 | 0 | 0 | 0 |
| matmul | 5-stage RV32IM (1-cycle mul) | 108,407 | 69,506 | 1.56 | 41 | 10,037 | 18,782 |
| matmul | 5-stage RV32IM (Booth mul) | 274,381 | 69,518 | 3.95 | 41 | 10,039 | 184,740 |

Whole-program counts from the simulator (startup and printing included). The single-cycle core has CPI = 1 but needs a much longer clock period; Stage 5 converts cycles to time using each core's max frequency.
