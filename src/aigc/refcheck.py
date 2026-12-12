"""Is this photo a good reference for Seedream? Checked on this machine: no API call, no cost.

Seedream copies what it sees in the reference: a cluttered background, a colour cast or a blurred edge comes back
in the pictures. These checks catch the common problems before money is spent. Every limit is PROVISIONAL (set by
judgement, not measured against results); the pre-study (aigc.prestudy) is how to find out what works for a product.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .vlm_qa import _to_lab, palette_coverage

LIMITS = {
    "min_side": 1024,           # px; Seedream sees at most ~2048, a smaller photo loses detail
    "min_sharpness": 60.0,      # Laplacian variance, sharpest area of a 512 px grey copy; lower = blurred
    "max_clipped": 0.05,        # share of pixels pure black or pure white
    "exposure": (70, 200),      # mean grey level
    "max_border_spread": 18.0,  # colour spread (CIELAB) along the edges; higher = busy background
    "max_aspect": 2.0,          # long side / short side
}


@dataclass
class RefReport:
    file: str
    width: int
    height: int
    sharpness: float
    exposure: float
    clipped: float
    border_spread: float
    gps: bool
    dominant: list[str]
    palette_coverage: float | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.warnings


def sharpness(grey: np.ndarray, tiles: int = 4) -> float:
    """Variance of the Laplacian in the sharpest of tiles x tiles areas: a plain studio background does not
    pull the number down, a blurred product does."""
    g = grey.astype(float)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    h, w = lap.shape[0] // tiles, lap.shape[1] // tiles
    return float(max(lap[i * h:(i + 1) * h, j * w:(j + 1) * w].var() for i in range(tiles) for j in range(tiles)))


def dominant_colours(image: Image.Image, n: int = 5) -> list[str]:
    """The n most common colours after reducing the photo to n colours, as hex."""
    small = image.convert("RGB").resize((128, 128))
    q = small.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal, counts = q.getpalette(), sorted(q.getcolors(), reverse=True)
    return ["#{:02X}{:02X}{:02X}".format(*pal[i * 3:i * 3 + 3]) for _, i in counts[:n]]


def border_spread(image: Image.Image, share: float = 0.06) -> float:
    a = np.asarray(image.convert("RGB").resize((256, 256)))
    k = max(1, int(256 * share))
    edge = np.concatenate([a[:k].reshape(-1, 3), a[-k:].reshape(-1, 3), a[:, :k].reshape(-1, 3), a[:, -k:].reshape(-1, 3)])
    return float(_to_lab(edge).std(axis=0).mean())


def check(path: str | Path, brand_colours: list[str] | None = None, max_delta_e: float = 25,
          limits: dict | None = None) -> RefReport:
    lim = {**LIMITS, **(limits or {})}
    path = Path(path)
    with Image.open(path) as raw:
        gps = bool(raw.getexif().get_ifd(0x8825)) if hasattr(raw, "getexif") else False
        im = ImageOps.exif_transpose(raw).convert("RGB")
    grey = np.asarray(im.convert("L").resize((512, round(512 * im.height / im.width))))
    r = RefReport(file=path.name, width=im.width, height=im.height, sharpness=round(sharpness(grey), 1),
                  exposure=round(float(grey.mean()), 1),
                  clipped=round(float(((grey <= 2) | (grey >= 253)).mean()), 4),
                  border_spread=round(border_spread(im), 1), gps=gps, dominant=dominant_colours(im))
    if brand_colours:
        r.palette_coverage = round(palette_coverage(im, brand_colours, max_delta_e), 3)
    w = r.warnings
    if min(im.size) < lim["min_side"]:
        w.append(f"small: shortest side {min(im.size)} px, use at least {lim['min_side']}")
    if max(im.size) / min(im.size) > lim["max_aspect"]:
        w.append("very long or very wide: crop closer to the product")
    if r.sharpness < lim["min_sharpness"]:
        w.append(f"soft or blurred (sharpness {r.sharpness}): Seedream will copy the blur")
    lo, hi = lim["exposure"]
    if not lo <= r.exposure <= hi:
        w.append(f"{'dark' if r.exposure < lo else 'bright'} (mean {r.exposure}): colours will shift")
    if r.clipped > lim["max_clipped"]:
        w.append(f"{r.clipped:.0%} of pixels pure black or white: detail is lost there")
    if r.border_spread > lim["max_border_spread"]:
        w.append(f"busy background (edge spread {r.border_spread}): a plain background keeps the product the focus")
    if gps:
        w.append("photo holds a GPS position (it is removed before upload, but do not share the original)")
    return r


def check_folder(folder: str | Path, brand_colours: list[str] | None = None) -> list[dict]:
    files = sorted(p for p in Path(folder).glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    return [asdict(r) | {"ok": r.ok} for r in (check(p, brand_colours) for p in files)]
