"""Turn Gemini's engravings on white into single-ink cut-outs for the website.

uv run --no-project --with pillow,numpy,scipy python scripts/cut_art.py <folder with the .jpg originals>
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

SRC, OUT = Path(sys.argv[1]), Path(__file__).resolve().parents[1] / "web" / "public" / "art"
INK, PAPER = np.array([38, 38, 198.0]), np.array([249, 249, 251.0])
FLYERS = {"owl": (30, 60, 565, 515), "stag": (560, 90, 975, 490), "planet": (350, 455, 670, 635),
          "moth": (70, 585, 535, 945), "scarab": (565, 610, 985, 955)}


def cut(img: Image.Image, name: str, fade: tuple[int, int] = (0, 0), quality: int = 58, lone: bool = False, vignette: bool = False) -> None:
    red = np.asarray(img.convert("RGB"), float)[..., 0]
    ink = np.clip((246 - red) / (246 - np.percentile(red, 0.5)), 0, 1)
    if lone:  # drop parts of the neighbours that reach into this crop
        near, _ = nd.label(nd.binary_dilation(ink > 0.08, iterations=2))
        edge = np.unique(np.concatenate([near[0], near[-1], near[:, 0], near[:, -1]]))
        ink[np.isin(near, edge[edge > 0])] = 0
    # Holes in the linework that the outside cannot reach stay solid paper, so pieces can overlap.
    walls = nd.binary_closing(np.pad(ink > 0.12, 8), iterations=2)
    label, _ = nd.label(~walls)
    outside = label == label[0, 0]
    solid = nd.gaussian_filter(nd.binary_erosion(~outside, iterations=2).astype(float), 0.7)[8:-8, 8:-8]
    alpha = np.maximum(ink, solid)
    ramp = np.ones(alpha.shape[1])
    if fade[0]:
        ramp[:fade[0]] = np.linspace(0, 1, fade[0])
    if fade[1]:
        ramp[-fade[1]:] = np.linspace(1, 0, fade[1])
    alpha *= ramp
    if vignette:  # a detail taken from a larger scene: fade to an oval
        y, x = np.ogrid[-1:1:alpha.shape[0] * 1j, -1:1:alpha.shape[1] * 1j]
        alpha *= np.clip((1 - np.hypot(x, y)) / 0.28, 0, 1)
    mix = np.divide(ink, alpha, out=np.zeros_like(ink), where=alpha > 0).clip(0, 1)[..., None]
    rgb = PAPER * (1 - mix) + INK * mix
    out = Image.fromarray(np.dstack([rgb, alpha * 255]).round().astype("uint8"), "RGBA")
    ys, xs = np.where(alpha > 0.1)
    out = out.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    out.save(OUT / f"{name}.avif", quality=quality, speed=4)
    print(name, out.size, (OUT / f"{name}.avif").stat().st_size // 1024, "kB")


OUT.mkdir(parents=True, exist_ok=True)
for name, fade in {"arch": (0, 0), "lynx": (0, 0), "garland": (0, 0), "seer": (150, 90), "lantern": (90, 90)}.items():
    cut(Image.open(SRC / f"{name}.jpg"), name, fade)
sheet = Image.open(SRC / "flyers.jpg")
for name, box in FLYERS.items():
    cut(sheet.crop(box), name, lone=True)
# Section pictures. Each uses its own engraving when there is one, otherwise a detail of the hero art.
DETAILS = {"step1": ("flyers", FLYERS["stag"], False), "step2": ("arch", (0, 40, 500, 910), True),
           "step3": ("flyers", FLYERS["owl"], False), "step4": ("seer", (690, 240, 1152, 720), True),
           "step5": ("lynx", (600, 380, 1152, 760), True), "step6": ("garland", (490, 0, 855, 512), False),
           "seeress": ("seer", (170, 180, 900, 864), True)}
for name, (file, box, vignette) in DETAILS.items():
    if (SRC / f"{name}.jpg").exists():
        cut(Image.open(SRC / f"{name}.jpg"), name)
    else:
        cut(Image.open(SRC / f"{file}.jpg").crop(box), name, lone=file == "flyers", vignette=vignette)
for name in ("demo", "check"):
    cut(Image.open(SRC / f"{name}.jpg"), name)
Image.open(SRC / "coast.jpg").save(OUT / "coast.avif", quality=55, speed=4)
for name, width in {"garland": 800, "arch": 400, "lynx": 580, "seer": 680}.items():  # smaller copies for phones
    big = Image.open(OUT / f"{name}.avif")
    big.resize((width, round(big.height * width / big.width)), Image.LANCZOS).save(OUT / f"{name}-small.avif", quality=62, speed=4)
