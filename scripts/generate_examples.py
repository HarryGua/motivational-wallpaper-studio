"""Generate the sample wallpapers shown in the project README."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from wallpaper_renderer import WallpaperConfig, save_wallpaper


def main() -> None:
    output = Path(__file__).resolve().parent.parent / "examples"
    output.mkdir(exist_ok=True)

    desktop = WallpaperConfig(
        text="把每一个今天，\n过成自己喜欢的样子。",
        signature="",
        theme_name="墨夜",
        output_width=2560,
        output_height=1600,
        font_scale=5.0,
    )
    save_wallpaper(desktop, output / "desktop-moye.png")

    phone = WallpaperConfig(
        text="慢慢来，\n比较快。",
        signature="",
        theme_name="晨曦",
        color_top="#F6E7D8",
        color_bottom="#DDAE86",
        text_color="#3B2A20",
        accent_color="#9A3412",
        output_width=1290,
        output_height=2796,
        font_scale=6.2,
        vertical=46,
    )
    save_wallpaper(phone, output / "phone-chenxi.png")
    print("Examples generated.")


if __name__ == "__main__":
    main()
