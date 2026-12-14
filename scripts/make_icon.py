"""Generate the Windows application icon without third-party asset files."""

from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    assets = Path(__file__).resolve().parent.parent / "assets"
    assets.mkdir(exist_ok=True)
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 248, 248), radius=64, fill="#6366F1")
    draw.rounded_rectangle((64, 76, 192, 96), radius=10, fill="#FFFFFF")
    draw.rounded_rectangle((64, 124, 160, 144), radius=10, fill="#FFFFFF")
    draw.rounded_rectangle((64, 172, 124, 188), radius=8, fill="#C7D2FE")
    image.save(
        assets / "app.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    image.save(assets / "app-preview.png", format="PNG")


if __name__ == "__main__":
    main()
