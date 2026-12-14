"""Windows desktop-wallpaper integration."""

from __future__ import annotations

import ctypes
import os
import winreg
from pathlib import Path


FIT_STYLES = {
    "fill": ("填充（可能裁切）", "10", "0"),
    "fit": ("适应（保留完整画面）", "6", "0"),
    "center": ("居中（不缩放）", "0", "0"),
    "stretch": ("拉伸（可能变形）", "2", "0"),
}


def set_windows_wallpaper(image_path: str | Path, fit: str = "fill") -> None:
    if os.name != "nt":
        raise OSError("一键设置壁纸目前仅支持 Windows；其他系统请导出图片后手动设置。")

    path = Path(image_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"找不到壁纸文件：{path}")
    style, tile = FIT_STYLES.get(fit, FIT_STYLES["fill"])[1:]

    # WallpaperStyle: 10=fill, 6=fit, 2=stretch, 0=center.
    # TileWallpaper must be off for these placement modes.
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Control Panel\Desktop",
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, style)
        winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile)

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SystemParametersInfoW.argtypes = [
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_wchar_p,
        ctypes.c_uint,
    ]
    user32.SystemParametersInfoW.restype = ctypes.c_bool

    SPI_SETDESKWALLPAPER = 20
    SPIF_UPDATEINIFILE = 0x01
    SPIF_SENDCHANGE = 0x02
    ok = user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER,
        0,
        str(path),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
    )
    if not ok:
        error = ctypes.get_last_error()
        raise OSError(f"Windows 未能应用壁纸（错误码 {error}）。")
