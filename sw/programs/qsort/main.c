// Quicksort of 1024 pseudo-random words: loads, stores, data-dependent branches.
#include "wakechip.h"
#define N 1024

static int32_t a[N];

static void qs(int32_t *v, int lo, int hi) {
  while (lo < hi) {
    int32_t p = v[(lo + hi) / 2];
    int i = lo, j = hi;
    while (i <= j) {
      while (v[i] < p) i++;
      while (v[j] > p) j--;
      if (i <= j) { int32_t t = v[i]; v[i] = v[j]; v[j] = t; i++; j--; }
    }
    if (j - lo < hi - i) { qs(v, lo, j); lo = i; } else { qs(v, i, hi); hi = j; }
  }
}

int main(void) {
  uint32_t x = 12345;
  for (int i = 0; i < N; i++) { x = x * 1103515245u + 12345u; a[i] = (int32_t)(x >> 1) - (1 << 30); }
  uint32_t c0 = rdcycle();
  qs(a, 0, N - 1);
  uint32_t c1 = rdcycle();
  for (int i = 1; i < N; i++)
    if (a[i - 1] > a[i]) { wc_puts("qsort: NOT sorted\n"); return 1; }
  wc_puts("qsort 1024: sorted, cycles="); wc_putu(c1 - c0); wc_putc('\n');
  return 0;
}
