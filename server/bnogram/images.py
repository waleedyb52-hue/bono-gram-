"""Turning an upload into pixels safely: known formats only, size and pixel limits, phone rotation applied."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageOps

MAGIC = {b"\xff\xd8\xff": "jpeg", b"\x89PNG\r\n\x1a\n": "png", b"RIFF": "webp"}


class BadImage(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code        # type | size | pixels | broken


def kind(b: bytes) -> str | None:
    for m, k in MAGIC.items():
        if b.startswith(m) and (k != "webp" or b[8:12] == b"WEBP"):
            return k
    return None


def decode(b: bytes, max_pixels: int, max_side: int = 4000) -> np.ndarray:
    """Bytes -> RGB uint8 array. Refuses anything that is not a JPEG, PNG or WebP, and decompression bombs."""
    if not kind(b):
        raise BadImage("type")
    try:
        with Image.open(io.BytesIO(b)) as im:
            if im.width * im.height > max_pixels or im.width < 200 or im.height < 200:
                raise BadImage("pixels")
            im.draft("RGB", (max_side, max_side))           # JPEG: decode straight at a smaller size when the photo is huge
            im = ImageOps.exif_transpose(im).convert("RGB")
            if max(im.size) > max_side:
                k = max_side / max(im.size)
                im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            return np.asarray(im, dtype=np.uint8).copy()
    except BadImage:
        raise
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise BadImage("broken")
