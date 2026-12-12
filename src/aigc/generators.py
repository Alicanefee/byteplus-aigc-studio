"""Generators. The real one is aigc.byteplus.SeedreamGenerator; this module holds the labelled mock."""
from __future__ import annotations

import time
from typing import Protocol

from PIL import Image, ImageDraw

from .schemas import GenParams


class Generator(Protocol):
    name: str

    def generate(self, p: GenParams) -> Image.Image: ...


class MockGenerator:
    """Draws a placeholder stamped MOCK, so the control flow can run without a key or a bill."""
    name = "mock"

    def __init__(self, background: str = "#C89F7B", delay_s: float = 0):
        self.background, self.delay_s = background, delay_s  # the delay stands in for model time

    def generate(self, p: GenParams) -> Image.Image:
        time.sleep(self.delay_s)
        img = Image.new("RGB", (p.width, p.height), self.background)
        ImageDraw.Draw(img).text((40, 40), f"MOCK - not a generated image\nseed {p.seed}", fill="#1F3A34")
        return img
