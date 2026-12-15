// Recursive Fibonacci: lots of calls, returns and branches (control hazards).
#include "wakechip.h"

static uint32_t fib(uint32_t n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }

int main(void) {
  uint32_t c0 = rdcycle(), i0 = rdinstret();
  uint32_t f = fib(20);
  uint32_t c1 = rdcycle(), i1 = rdinstret();
  wc_puts("fib(20) = "); wc_putu(f);
  wc_puts("  cycles="); wc_putu(c1 - c0);
  wc_puts(" instret="); wc_putu(i1 - i0); wc_putc('\n');
  return f == 6765 ? 0 : 1;
}
