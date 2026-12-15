// int8 x int8 -> int32 matrix multiply: the kernel the accelerator replaces
// in Stages 3 and 4. The checksum must match on every core.
#include "wakechip.h"
#define M 16
#define K 32
#define N 16
#define EXPECTED_SUM 0x58c59b44u  /* computed in Python */

static int8_t A[M][K], B[K][N];
static int32_t C[M][N];

int main(void) {
  uint32_t x = 7;
  for (int i = 0; i < M; i++)
    for (int k = 0; k < K; k++) { x = x * 1664525u + 1013904223u; A[i][k] = (int8_t)(x >> 24); }
  for (int k = 0; k < K; k++)
    for (int j = 0; j < N; j++) { x = x * 1664525u + 1013904223u; B[k][j] = (int8_t)(x >> 24); }

  uint32_t c0 = rdcycle();
  for (int i = 0; i < M; i++)
    for (int j = 0; j < N; j++) {
      int32_t acc = 0;
      for (int k = 0; k < K; k++) acc += (int32_t)A[i][k] * (int32_t)B[k][j];
      C[i][j] = acc;
    }
  uint32_t c1 = rdcycle();

  uint32_t sum = 0;
  for (int i = 0; i < M; i++)
    for (int j = 0; j < N; j++) sum = sum * 31u + (uint32_t)C[i][j];
  wc_puts("matmul 16x32x16 int8: checksum=0x"); wc_puthex(sum);
  wc_puts(" cycles="); wc_putu(c1 - c0); wc_putc('\n');
  return sum == EXPECTED_SUM ? 0 : 2;
}
