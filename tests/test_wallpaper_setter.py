from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from wallpaper_setter import set_windows_wallpaper


class WallpaperSetterTests(unittest.TestCase):
    @patch("wallpaper_setter.ctypes.WinDLL")
    @patch("wallpaper_setter.winreg.SetValueEx")
    @patch("wallpaper_setter.winreg.OpenKey")
    def test_set_wallpaper_calls_windows_api(
        self,
        open_key: MagicMock,
        set_value: MagicMock,
        win_dll: MagicMock,
    ) -> None:
        user32 = win_dll.return_value
        user32.SystemParametersInfoW.return_value = 1
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / "wallpaper.png"
            image.write_bytes(b"test")
            set_windows_wallpaper(image, "fit")

        open_key.assert_called_once()
        self.assertEqual(set_value.call_count, 2)
        api_args = user32.SystemParametersInfoW.call_args.args
        self.assertEqual(api_args[0], 20)
        self.assertEqual(api_args[1], 0)
        self.assertTrue(api_args[2].endswith("wallpaper.png"))
        self.assertEqual(api_args[3], 3)

    def test_missing_image_is_rejected(self) -> None:
        with self.assertRaises(FileNotFoundError):
            set_windows_wallpaper("definitely-not-here.png")


if __name__ == "__main__":
    unittest.main()
