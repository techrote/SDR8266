"""Original deterministic low-resolution monochrome procedural instruments.

Scene names and broad visual directions acknowledge Diviner/VIBEWARE; no
upstream source, glyphs or assets are copied. Integer triangle waves make the
first three families practical reference targets for microcontrollers.
"""
from __future__ import annotations

import numpy as np

SCENES = ("plasma", "gate", "kaleido", "ashfire", "rain", "trails", "phosphor", "phasespace", "testcard")


def _tri(x):
    p = np.asarray(x, dtype=np.int64) & 511
    return np.where(p < 256, p, 511 - p)


def render_scene(name, width, height, frame_index=0) -> np.ndarray:
    name = str(name).lower()
    if name not in SCENES:
        raise ValueError(f"unknown scene {name!r}")
    if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in (width, height, frame_index)):
        raise ValueError("dimensions and frame index must be integers")
    if not 1 <= width <= 320 or not 1 <= height <= 240 or not 0 <= frame_index <= 1_000_000:
        raise ValueError("scene bounds: width1..320 height1..240 frame0..1000000")
    y, x = np.mgrid[0:height, 0:width]
    u = x * 512 // width - 256
    v = y * 512 // height - 256
    t = int(frame_index)
    if name == "plasma":
        image = (_tri(3*u + 7*t) + _tri(2*v - 11*t) + _tri(u + v + 5*t)) // 3
    elif name == "gate":
        radius = np.maximum(np.abs(u), np.abs(v)) + 10
        depth = 65536 // radius
        bars = ((depth + 12*t) >> 5) & 1
        rays = ((u * 256 // radius + v * 128 // radius) >> 5) & 1
        image = 20 + 160 * bars + 65 * rays
        image = image * np.minimum(radius, 100) // 100
    elif name == "kaleido":
        # Integer shear approximates changing orientation without a lookup
        # table shared with the independent embedded implementation.
        a = _tri(t*3) - 128
        b = _tri(t*3 + 128) - 128
        p = np.abs((u*a - v*b) // 128)
        q = np.abs((u*b + v*a) // 128)
        image = _tri(3*np.maximum(p, q) + 2*np.minimum(p, q) - t*9)
    elif name == "ashfire":
        # Stateless integer hash makes random access reproducible across OSes.
        h = (x.astype(np.uint64)*1103515245 + (y+t).astype(np.uint64)*12345 + 0x9E3779B9)
        noise = ((h ^ (h >> 13)) & 255).astype(np.int64)
        wave = _tri(u*3 + v + t*13)
        image = np.clip((3*wave + noise)//4 + y*230//height - 140, 0, 255)
    elif name == "rain":
        col = x // max(2, width//24)
        speed = 1 + (col*17 % 5)
        head = (t*speed + col*31) % (height+24)
        distance = (head-y) % (height+24)
        glyph = ((x*13 ^ y*23 ^ col*71) & 7) < 4
        image = np.where((distance < 24) & glyph, 255-distance*9, 0)
    elif name in ("trails", "phosphor", "phasespace"):
        image = np.zeros((height, width), dtype=np.int64)
        history = 24 if name != "phasespace" else 1
        for age in range(history-1, -1, -1):
            phase = t-age
            if name == "phosphor":
                # Explicit compact intensity feedback, seeded by an orbit.
                image = (image*3 + np.roll(image, 1, axis=0) + np.roll(image, -1, axis=1)) * 48 // 256
            cx = (_tri(phase*11)-128)*width//300 + width//2
            cy = (_tri(phase*7+91)-128)*height//300 + height//2
            d = np.abs(x-cx) + np.abs(y-cy)
            amplitude = 255 if name == "phosphor" else 255-age*9
            spot = np.clip(amplitude - d*max(3, 320//width), 0, 255)
            if name == "phasespace":
                spot = np.where(np.abs(_tri(u*2+t*7)-_tri(v*3-t*11)) < 12, 245, spot//4)
            image = np.maximum(image, spot)
    else:
        image = np.minimum(x*8//width, 7)*255//7
        image = np.where((y >= height*3//4) & (((x//4) ^ (y//4)) & 1), 255, image)
    return np.clip(image, 0, 255).astype(np.uint8)


def ordered_dither(frame, levels=4) -> np.ndarray:
    a = np.asarray(frame)
    if a.dtype != np.uint8 or a.ndim != 2 or not 2 <= levels <= 16:
        raise ValueError("uint8 image and 2..16 levels required")
    bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
    y, x = np.indices(a.shape)
    q = np.floor(a/255.0*(levels-1) + (bayer[y%4, x%4]+0.5)/16)
    return np.clip(np.rint(q*255/(levels-1)), 0, 255).astype(np.uint8)
