"""Generate NaijaTutor AI launcher icons and splash screens (green "NT" mark).

Run: python scripts/make_icons.py   (needs Pillow). Replace with designed artwork any time.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
GREEN = (11, 122, 62, 255)
WHITE = (255, 255, 255, 255)


def font(size: int) -> ImageFont.ImageFont:
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def mark(
    size: int, *, round_: bool = False, background: bool = True, scale: float = 0.42
) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if background:
        if round_:
            d.ellipse((0, 0, size - 1, size - 1), fill=GREEN)
        else:
            d.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * 0.22), fill=GREEN)
    f = font(int(size * scale))
    box = d.textbbox((0, 0), "NT", font=f)
    w, h = box[2] - box[0], box[3] - box[1]
    d.text(
        ((size - w) / 2 - box[0], (size - h) / 2 - box[1]),
        "NT",
        font=f,
        fill=WHITE if background else GREEN,
    )
    return img


def splash(w: int, h: int) -> Image.Image:
    img = Image.new("RGBA", (w, h), GREEN)
    s = int(min(w, h) * 0.28)
    m = mark(s, background=False, scale=0.6)
    white = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(white).rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=WHITE)
    white.alpha_composite(m)
    img.alpha_composite(white, ((w - s) // 2, (h - s) // 2))
    return img


def main() -> None:
    res = ROOT / "android/app/src/main/res"
    sizes = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for density, px in sizes.items():
        folder = res / f"mipmap-{density}"
        if not folder.exists():
            continue
        mark(px).save(folder / "ic_launcher.png")
        mark(px, round_=True).save(folder / "ic_launcher_round.png")
        fg = int(px * 108 / 48)  # adaptive icon foreground canvas
        canvas = Image.new("RGBA", (fg, fg), (0, 0, 0, 0))
        inner = mark(int(fg * 0.6), background=True)
        canvas.alpha_composite(inner, ((fg - inner.width) // 2, (fg - inner.height) // 2))
        canvas.save(folder / "ic_launcher_foreground.png")
    for png in res.glob("drawable*/splash.png"):
        with Image.open(png) as old:
            size = old.size
        splash(*size).save(png)
    ios_icon = ROOT / "ios/App/App/Assets.xcassets/AppIcon.appiconset/AppIcon-512@2x.png"
    if ios_icon.exists():
        icon = Image.new("RGB", (1024, 1024), GREEN[:3])
        icon.paste(mark(1024), (0, 0), mark(1024))
        icon.save(ios_icon)
    for png in (ROOT / "ios/App/App/Assets.xcassets/Splash.imageset").glob("*.png"):
        with Image.open(png) as old:
            size = old.size
        splash(*size).convert("RGB").save(png)
    print("icons written")


if __name__ == "__main__":
    main()
