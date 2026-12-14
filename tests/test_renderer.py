from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from wallpaper_renderer import (
    THEMES,
    WallpaperConfig,
    _load_font,
    _wrap_line,
)
from wallpaper_renderer import (
    get_primary_screen_size,
    ratio_presets,
    render_wallpaper,
    save_wallpaper,
    validate_export_size,
)


class RendererTests(unittest.TestCase):
    def test_screen_and_presets(self) -> None:
        width, height = get_primary_screen_size()
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)
        presets = ratio_presets()
        self.assertGreaterEqual(len(presets), 8)
        self.assertEqual(presets[-1][1:], (0, 0))

    def test_all_themes_have_valid_colors(self) -> None:
        for theme in THEMES.values():
            for value in theme.values():
                self.assertRegex(value, r"^#[0-9A-F]{6}$")

    def test_wrap_chinese_and_long_english_word(self) -> None:
        font = _load_font(32, "yahei")
        lines = _wrap_line("不忘初心，方得始终。", font, 220)
        self.assertGreater(len(lines), 1)
        long_lines = _wrap_line("Supercalifragilisticexpialidocious", font, 180)
        self.assertGreater(len(long_lines), 1)
        self.assertEqual("".join(long_lines), "Supercalifragilisticexpialidocious")

    def test_render_every_preset_ratio(self) -> None:
        for name, width, height in ratio_presets()[1:-1]:
            with self.subTest(name=name):
                preview_w = 240
                preview_h = max(32, round(preview_w * height / width))
                config = WallpaperConfig(output_width=width, output_height=height)
                image = render_wallpaper(config, preview_w, preview_h)
                self.assertEqual(image.size, (preview_w, preview_h))
                self.assertEqual(image.mode, "RGB")
                self.assertGreater(max(image.getextrema()[0]), 0)

    def test_long_text_signature_and_solid_background(self) -> None:
        config = WallpaperConfig(
            text="保持耐心。" * 120,
            signature="—— 测试出处",
            background_style="solid",
            alignment="left",
        )
        image = render_wallpaper(config, 480, 300)
        self.assertEqual(image.size, (480, 300))

    def test_text_actually_changes_the_image(self) -> None:
        blank = WallpaperConfig(text="", shadow=False)
        quoted = WallpaperConfig(text="不忘初心", signature="出处", shadow=False)
        base_image = render_wallpaper(blank, 640, 400)
        text_image = render_wallpaper(quoted, 640, 400)
        difference = ImageChops.difference(base_image, text_image)
        self.assertIsNotNone(difference.getbbox())
        changed_pixels = sum(difference.convert("L").histogram()[21:])
        self.assertGreater(changed_pixels, 500)

    def test_image_background_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            background = root / "background.png"
            Image.new("RGB", (160, 120), (30, 90, 140)).save(background)
            config = WallpaperConfig(
                background_style="image",
                background_image=str(background),
                image_dim=35,
            )
            self.assertEqual(render_wallpaper(config, 320, 200).size, (320, 200))

            config.background_image = str(root / "missing.jpg")
            self.assertEqual(render_wallpaper(config, 320, 200).size, (320, 200))

    def test_save_png_and_jpeg(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = WallpaperConfig(output_width=640, output_height=400)
            png_path = save_wallpaper(config, root / "quote.png")
            jpg_path = save_wallpaper(config, root / "quote.jpg")
            self.assertEqual(png_path.suffix, ".png")
            self.assertEqual(jpg_path.suffix, ".jpg")
            with Image.open(png_path) as image:
                self.assertEqual(image.size, (640, 400))
            with Image.open(jpg_path) as image:
                self.assertEqual(image.size, (640, 400))

    def test_config_round_trip_and_unknown_fields(self) -> None:
        config = WallpaperConfig(text="测试", output_width=1000, output_height=800)
        data = config.to_dict()
        data["unknown_future_field"] = "ignored"
        restored = WallpaperConfig.from_dict(data)
        self.assertEqual(restored.text, "测试")
        self.assertEqual(restored.output_width, 1000)
        self.assertEqual(restored.output_height, 800)

    def test_size_validation(self) -> None:
        with self.assertRaises(ValueError):
            validate_export_size(100, 100)
        with self.assertRaises(ValueError):
            validate_export_size(7680, 7680)
        validate_export_size(2560, 1600)


if __name__ == "__main__":
    unittest.main()
