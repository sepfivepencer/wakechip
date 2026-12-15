# Stage 4 concepts, in plain English

## 1. From audio to a decision

Audio (16 kHz) -> MFCC features (49 frames x 10 numbers per second) -> three
convolution layers -> average over time -> 2 scores (not-wake, wake). The
chip gets a new 1 s window every 250 ms. The `wake_debounce` FSM from
Stage 1 needs 2 "wake" windows in a row before it raises the **wake** pin, then
ignores the next 4 windows, so one spoken word gives one wake event.

## 2. Convolution = matrix multiply (im2col)

A 1-D convolution with kernel 3 and stride 2 looks at 3 frames at a time and
jumps 2 frames. Lay each 3-frame window out as one row and the whole layer
becomes `rows x weights`, the matrix multiply the NPU already does. Because
the frames are stored one after another in memory, the window for output t
is just the 3*C bytes starting at frame 2t: the NPU's `A_STRIDE = 2*C`, and
no copying is needed.

## 3. Quantization (float -> int8)

Training uses float. For the chip, each tensor gets one scale `s`:
`real ~= s * int8`. Then
- conv: `acc(int32) = sum x_q * w_q`, and `real = s_x * s_w * acc`;
- next layer wants `int8 = real / s_out`, so multiply acc by
  `M = s_x * s_w / s_out`. M < 1 is a real number, so it's stored as
  `mult / 2^shift` (fixed point) and done by the requant unit;
- bias is stored pre-scaled by `s_x * s_w` so it adds straight to acc.
Scales come from running the float model on training data (calibration).
Result: int8 accuracy equals float accuracy here (97.7%).

## 4. Bit-exactness

There are three implementations of the same integer math: Python
(`int_forward`), C on the CPU, and the NPU. All three must produce exactly
the same logits for every window. If they agree to the bit, any accuracy
number measured in Python holds on the chip.

## 5. Amdahl's law

The NPU makes the convolutions 80-140x faster, but the average pool still
runs on the CPU. With the NPU it's ~20% of the time. Overall speedup is 101x,
not 140x. Speeding up one part only helps as much as that part's share
of the total.

## 6. Hardware/software interface

The C driver (`sw/kws/kws.c`, `dense_npu`) writes addresses, sizes and the
requant parameters into MMIO registers, starts one operation per 8-column
tile, and polls STATUS. Data stays in shared RAM: the NPU reads it with DMA.
No copies, no special memory.
