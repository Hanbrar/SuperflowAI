"""Build every logo asset from logo_update.png, kept exactly as drawn (original colours).

Outputs:
  app/assets/brand/fox.png, fox-128.png, fox-64.png, fox-32.png   app UI
  website/assets/fox.png, favicon.png, apple-touch-icon.png, og.png
  app_icon.ico                                                    Windows EXE icon

Usage:  python tools/make_sprite.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "logo_update.png"
BRAND = ROOT / "app" / "assets" / "brand"
WEB = ROOT / "website" / "assets"


def trimmed() -> Image.Image:
    im = Image.open(SRC).convert("RGBA")
    # Clean the faint anti-alias haze around the art so edges stay crisp on white and black.
    alpha = im.getchannel("A").point(lambda a: 255 if a > 128 else 0)
    im.putalpha(alpha)
    return im.crop(alpha.getbbox())


def square(img: Image.Image, pad_ratio: float = 0.04) -> Image.Image:
    side = int(max(img.size) * (1 + 2 * pad_ratio))
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.paste(img, ((side - img.width) // 2, (side - img.height) // 2), img)
    return out


def fit(img: Image.Image, size: int) -> Image.Image:
    out = img.copy()
    out.thumbnail((size, size), Image.Resampling.LANCZOS)
    return out


def main() -> None:
    BRAND.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)
    fox = trimmed()
    sq = square(fox)

    fit(fox, 512).save(BRAND / "fox.png")
    for s in (128, 64, 32):
        fit(sq, s).save(BRAND / f"fox-{s}.png")

    fit(fox, 640).save(WEB / "fox.png")
    fit(sq, 64).save(WEB / "favicon.png")
    apple = Image.new("RGBA", (180, 180), (255, 255, 255, 255))
    a = fit(sq, 156)
    apple.alpha_composite(a, ((180 - a.width) // 2, (180 - a.height) // 2))
    apple.convert("RGB").save(WEB / "apple-touch-icon.png")

    og = Image.new("RGBA", (1200, 630), (255, 255, 255, 255))
    big = fit(fox, 440)
    og.alpha_composite(big, ((1200 - big.width) // 2, (630 - big.height) // 2))
    og.convert("RGB").save(WEB / "og.png")

    sq.resize((256, 256), Image.Resampling.LANCZOS).save(
        ROOT / "app_icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("built logo assets from", SRC.name, fox.size)


if __name__ == "__main__":
    main()
