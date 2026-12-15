# Wake-word model

**This is a stand-in model.** The plan is to run the model I train with my own
TinyTorch framework. Until it's exported, this folder holds a small model
with the same shape of pipeline, trained here with plain NumPy, so the chip
and software can be built and measured end to end.

| | |
|---|---|
| Task | detect the word **"marvin"** in 1 s of 16 kHz audio |
| Data | Google Speech Commands v0.02: "marvin" vs 13 other words + background noise; official train/val/test split |
| Features | 49 frames x 10 MFCC (30 ms window, 20 ms hop), computed on the host (`features.py`) |
| Network | conv1d(10->32,k3,s2)-ReLU, conv1d(32->32,k3,s2)-ReLU x2, global average pool, dense(32->2) |
| Size | 7,328 int8 weights |
| Test accuracy | float32 **97.7%**, int8 **97.7%** (recall 92.8%, false alarms 0.95%) on 930 test clips |

## Files

- `features.py`: MFCC front end (NumPy).
- `dataset.py`: builds `build/kws_data.npz` from the dataset folder.
- `kws_model.py`: training math, int8 post-training quantization, and **`int_forward`, the bit-exact integer reference** that the C program and the NPU must match.
- `train.py`: trains, quantizes and writes `wakechip_kws.npz`.
- `export_c.py`: writes `sw/kws/model_data.h` from the `.npz`.
- `make_inputs.py`: writes `inputs/*.hex` (features the simulator loads) and the expected logits.

## Swapping in my TinyTorch model

`wakechip_kws.npz` is the interface. A converter from TinyTorch's export only
needs to write these keys:

| key | type | meaning |
|---|---|---|
| `W0` `W1` `W2` | int8 `[3*Cin, Cout]` | conv weights in im2col order: row = frame-major `(k*Cin + c)` |
| `b0` `b1` `b2` | int32 `[Cout]` | bias in accumulator scale (`s_in * s_w`) |
| `mult0..2`, `shift0..2` | int | requant: `y = sat8(round(acc * mult / 2^shift))`, ReLU after each conv |
| `mult_gap`, `shift_gap` | int | rescale of the time-sum in the average pool |
| `Wfc` | int8 `[32, 2]`, `bfc` int32 `[2]` | final dense layer, int32 logits |
| `mean` `std` `s_x` | float | input normalization and input scale |

Then run `python3 model/export_c.py` and `make sw`. A different architecture
needs matching changes in `sw/kws/kws.c` (layer list) and in `int_forward`.

## Data license

Speech Commands is by Google, released under CC BY 4.0
(Warden, "Speech Commands: A Dataset for Limited-Vocabulary Speech Recognition", 2018).
`inputs/` contains int8 MFCC features computed from a few of its test clips.
