// kws.c - bare-metal int8 wake-word inference for WakeChip.
//
// Build with USE_NPU=1 (layers run on the accelerator) or USE_NPU=0 (the
// same integer math in C on the CPU). Both must print identical logits,
// which also match the Python reference (model/kws_model.py: int_forward).
//
// Input: int8 MFCC windows placed in RAM by the simulator (+feat=...),
// see model/make_inputs.py for the layout.
#include "wakechip.h"
#include "npu.h"
#include "model_data.h"

#ifndef USE_NPU
#define USE_NPU 1
#endif

#define FEAT_BASE 0x000C0000u
#define T0 49
#define C0 10
#define T1 24
#define T2 11
#define T3 5
#define CH 32

static int8_t h1[T1 * CH] __attribute__((aligned(8)));
static int8_t h2[T2 * CH] __attribute__((aligned(8)));
static int8_t h3[T3 * CH] __attribute__((aligned(8)));
static int8_t g[CH] __attribute__((aligned(8)));
static int32_t logits[8] __attribute__((aligned(8)));

// int32 -> int8 exactly like the NPU's requant unit.
static int8_t requant(int32_t v, int32_t mult, int shift, int relu) {
  int64_t p = (int64_t)v * (int64_t)mult;
  if (shift) p = (p + ((int64_t)1 << (shift - 1))) >> shift;
  if (relu && p < 0) p = 0;
  if (p > 127) p = 127;
  if (p < -128) p = -128;
  return (int8_t)p;
}

// out[m][n] = post(sum_k A[m*a_stride + k] * W[k*N + n] + bias[n])
// out is int8 (requantized) if out_int8, else int32 (no requant).
__attribute__((unused)) static void dense_cpu(const int8_t *A, int a_stride, int M, int K, const int8_t *W, int N,
                      const int32_t *bias, int32_t mult, int shift, int relu, void *out,
                      int out_int8) {
  for (int m = 0; m < M; m++) {
    const int8_t *a = A + m * a_stride;
    for (int n = 0; n < N; n++) {
      int32_t acc = bias[n];
      const int8_t *w = W + n;
      for (int k = 0; k < K; k++) acc += (int32_t)a[k] * (int32_t)w[k * N];
      if (out_int8) ((int8_t *)out)[m * N + n] = requant(acc, mult, shift, relu);
      else ((int32_t *)out)[m * N + n] = acc;
    }
  }
}

__attribute__((unused)) static void dense_npu(const int8_t *A, int a_stride, int M, int K, const int8_t *W, int N,
                      const int32_t *bias, int32_t mult, int shift, int relu, void *out,
                      int out_int8) {
  int esz = out_int8 ? 1 : 4;
  NPU_A_ADDR = (uint32_t)A;
  NPU_A_STRIDE = (uint32_t)a_stride;
  NPU_W_STRIDE = (uint32_t)N;
  NPU_C_STRIDE = (uint32_t)(N * esz);
  NPU_M = (uint32_t)M;
  NPU_K = (uint32_t)K;
  NPU_QMULT = (uint32_t)mult;
  NPU_QSHIFT = (uint32_t)shift;
  for (int n0 = 0; n0 < N; n0 += 8) {   // one 8-column output tile per START
    NPU_W_ADDR = (uint32_t)(W + n0);
    NPU_C_ADDR = (uint32_t)((uint8_t *)out + n0 * esz);
    NPU_BIAS_ADDR = (uint32_t)(bias + n0);
    NPU_CTRL = NPU_START | NPU_USE_BIAS | (n0 == 0 ? NPU_LOAD_A : 0) |
               (out_int8 ? NPU_OUT_INT8 : 0) | (relu ? NPU_RELU : 0);
    while (NPU_STATUS & 1) { }
  }
}

#if USE_NPU
#define DENSE dense_npu
#else
#define DENSE dense_cpu
#endif

static uint32_t cyc[5];

// Returns 1 for "wake".
static int infer(const int8_t *x) {
  uint32_t t0 = rdcycle();
  // conv1d k3 s2 = dense over rows of 3 frames. Row t starts at frame 2t, so
  // A_STRIDE = 2 * channels. Layer 1 reads K = 32 bytes (30 real + 2 that
  // belong to the next frame); their weights are 0, so they add nothing.
  DENSE(x, 2 * C0, T1, 32, W0, CH, B0, MULT0, SHIFT0, 1, h1, 1);
  uint32_t t1 = rdcycle();
  DENSE(h1, 2 * CH, T2, 3 * CH, W1, CH, B1, MULT1, SHIFT1, 1, h2, 1);
  uint32_t t2 = rdcycle();
  DENSE(h2, 2 * CH, T3, 3 * CH, W2, CH, B2, MULT2, SHIFT2, 1, h3, 1);
  uint32_t t3 = rdcycle();
  // global average pool on the CPU: sum over time, then rescale to int8
  for (int c = 0; c < CH; c++) {
    int32_t s = 0;
    for (int t = 0; t < T3; t++) s += h3[t * CH + c];
    g[c] = requant(s, MULT_GAP, SHIFT_GAP, 0);
  }
  uint32_t t4 = rdcycle();
  DENSE(g, CH, 1, CH, WFC, 8, BFC, 1, 0, 0, logits, 0);
  uint32_t t5 = rdcycle();
  cyc[0] += t1 - t0; cyc[1] += t2 - t1; cyc[2] += t3 - t2; cyc[3] += t4 - t3; cyc[4] += t5 - t4;
  return logits[1] > logits[0];
}

int main(void) {
  uint32_t n = *(volatile uint32_t *)FEAT_BASE;
  wc_puts(USE_NPU ? "kws: NPU backend\n" : "kws: CPU backend\n");
  for (uint32_t i = 0; i < n; i++) {
    const int8_t *x = (const int8_t *)(FEAT_BASE + 16 + 512 * i);
    int wake = infer(x);
    WAKE_FRAME = (uint32_t)wake;   // per-window decision -> debounce FSM
    wc_puts("window "); wc_putu(i);
    wc_puts(" logits "); wc_puti(logits[0]); wc_putc(' '); wc_puti(logits[1]);
    wc_puts(wake ? " -> wake\n" : " -> -\n");
  }
  const char *names[5] = {"conv1", "conv2", "conv3", "gap", "fc"};
  for (int l = 0; l < 5; l++) {
    wc_puts("LAYER "); wc_puts(names[l]); wc_putc(' '); wc_putu(cyc[l] / n); wc_putc('\n');
  }
  wc_puts("WAKE_COUNT "); wc_putu(WAKE_COUNT); wc_putc('\n');
  return 0;
}
