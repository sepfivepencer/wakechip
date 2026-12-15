#!/usr/bin/env python3
"""Render a sky130 GDS to a PNG showing the routing metals (met1..met5).

    pip install klayout numpy pillow
    python3 asic/scripts/render_gds.py <in.gds> <out.png> [size_px]

Each metal layer is rasterised on its own, then the layers are blended
bottom-up with partial opacity so the wiring stays visible.
"""
import sys

import klayout.db as db
import numpy as np
from PIL import Image

# (name, GDS layer, datatype, RGB, opacity)
LAYERS = [
    ("met1", 68, 20, (70, 120, 230), 0.55),
    ("met2", 69, 20, (230, 80, 70), 0.55),
    ("met3", 70, 20, (60, 190, 110), 0.55),
    ("met4", 71, 20, (240, 180, 40), 0.65),
    ("met5", 72, 20, (190, 140, 255), 0.45),
]
BG = (16, 20, 24)


def main():
    gds, png = sys.argv[1], sys.argv[2]
    size = int(sys.argv[3]) if len(sys.argv) > 3 else 1600
    ly = db.Layout()
    ly.read(gds)
    top = ly.top_cell()
    bb = top.dbbox()
    scale = (size - 1) / max(bb.width(), bb.height())
    img = np.zeros((size, size, 3), np.float32)
    img[:] = BG
    for name, layer, dt, rgb, alpha in LAYERS:
        li = ly.find_layer(layer, dt)
        if li is None:
            continue
        mask = np.zeros((size, size), bool)
        it = top.begin_shapes_rec(li)
        while not it.at_end():
            b = it.shape().dbbox().transformed(it.dtrans())
            x0 = int((b.left - bb.left) * scale)
            x1 = max(x0 + 1, int((b.right - bb.left) * scale))
            y0 = int((bb.top - b.top) * scale)
            y1 = max(y0 + 1, int((bb.top - b.bottom) * scale))
            mask[y0:y1, x0:x1] = True
            it.next()
        img[mask] = img[mask] * (1 - alpha) + np.array(rgb, np.float32) * alpha
        print(f"{name}: {mask.mean() * 100:.0f}% covered")
    Image.fromarray(img.clip(0, 255).astype(np.uint8)).save(png)
    print("wrote", png)


if __name__ == "__main__":
    main()
