"""Render quote wallpapers with Pillow.

The renderer is independent of Tk so it can also be tested or reused from a
command-line script.  All font sizes are proportional to image width, which
keeps the same design coherent across phone, tablet, and desktop ratios.
"""

from __future__ import annotations

import ctypes
import math
import os
import re
from ctypes import wintypes
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps


FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

# id, display name, filename.  The first existing file is used.
FONT_CHOICES: tuple[tuple[str, str, str], ...] = (
    ("yahei-light", "微软雅黑 Light", "msyhl.ttc"),
    ("yahei", "微软雅黑", "msyh.ttc"),
    ("yahei-bold", "微软雅黑 Bold", "msyhbd.ttc"),
    ("dengxian", "等线", "Deng.ttf"),
    ("simhei", "黑体", "simhei.ttf"),
    ("simsun", "宋体", "simsun.ttc"),
)

THEMES: dict[str, dict[str, str]] = {
    "墨夜": {
        "top": "#1F2937",
        "bottom": "#030712",
        "text": "#F9FAFB",
        "accent": "#C4B5FD",
    },
    "深海": {
        "top": "#0B3B5A",
        "bottom": "#06141F",
        "text": "#ECFEFF",
        "accent": "#67E8F9",
    },
    "森林": {
        "top": "#173F35",
        "bottom": "#071A14",
        "text": "#F0FDF4",
        "accent": "#BEF264",
    },
    "暮霞": {
        "top": "#5B2348",
        "bottom": "#170B1F",
        "text": "#FFF7ED",
        "accent": "#F9A8D4",
    },
    "晨曦": {
        "top": "#F6E7D8",
        "bottom": "#DDAE86",
        "text": "#3B2A20",
        "accent": "#9A3412",
    },
    "留白": {
        "top": "#FAFAF8",
        "bottom": "#DCDCD6",
        "text": "#18181B",
        "accent": "#EA580C",
    },
}

ALIGNMENTS = {"center": "居中", "left": "左对齐", "right": "右对齐"}


def _display_mode_size() -> tuple[int, int] | None:
    """Return the physical primary-display size without changing DPI mode."""
    if os.name != "nt":
        return None

    class DEVMODEW(ctypes.Structure):
        _fields_ = [
            ("dmDeviceName", wintypes.WCHAR * 32),
            ("dmSpecVersion", wintypes.WORD),
            ("dmDriverVersion", wintypes.WORD),
            ("dmSize", wintypes.WORD),
            ("dmDriverExtra", wintypes.WORD),
            ("dmFields", wintypes.DWORD),
            ("dmPosition", wintypes.POINT),
            ("dmDisplayOrientation", wintypes.DWORD),
            ("dmDisplayFixedOutput", wintypes.DWORD),
            ("dmColor", wintypes.SHORT),
            ("dmDuplex", wintypes.SHORT),
            ("dmYResolution", wintypes.SHORT),
            ("dmTTOption", wintypes.SHORT),
            ("dmCollate", wintypes.SHORT),
            ("dmFormName", wintypes.WCHAR * 32),
            ("dmLogPixels", wintypes.WORD),
            ("dmBitsPerPel", wintypes.DWORD),
            ("dmPelsWidth", wintypes.DWORD),
            ("dmPelsHeight", wintypes.DWORD),
            ("dmDisplayFlags", wintypes.DWORD),
            ("dmDisplayFrequency", wintypes.DWORD),
            ("dmICMMethod", wintypes.DWORD),
            ("dmICMIntent", wintypes.DWORD),
            ("dmMediaType", wintypes.DWORD),
            ("dmDitherType", wintypes.DWORD),
            ("dmReserved1", wintypes.DWORD),
            ("dmReserved2", wintypes.DWORD),
            ("dmPanningWidth", wintypes.DWORD),
            ("dmPanningHeight", wintypes.DWORD),
        ]

    try:
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        # ENUM_CURRENT_SETTINGS = -1.
        if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(mode)):
            if mode.dmPelsWidth > 0 and mode.dmPelsHeight > 0:
                return int(mode.dmPelsWidth), int(mode.dmPelsHeight)
    except (AttributeError, OSError, ValueError):
        pass
    return None


def get_primary_screen_size() -> tuple[int, int]:
    return _display_mode_size() or (1920, 1080)


def ratio_presets() -> list[tuple[str, int, int]]:
    screen_w, screen_h = get_primary_screen_size()
    return [
        (f"本机屏幕 · {screen_w}×{screen_h}", screen_w, screen_h),
        ("桌面 16:9 · 4K", 3840, 2160),
        ("桌面 16:10", 2560, 1600),
        ("超宽屏 21:9", 3440, 1440),
        ("平板 4:3", 2048, 1536),
        ("手机 9:16", 1440, 2560),
        ("手机 19.5:9", 1290, 2796),
        ("方形 1:1", 2160, 2160),
        ("自定义尺寸", 0, 0),
    ]


def normalize_hex(value: Any, default: str = "#000000") -> str:
    if isinstance(value, str):
        candidate = value.strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", candidate):
            return candidate.upper()
        if re.fullmatch(r"[0-9a-fA-F]{6}", candidate):
            return f"#{candidate.upper()}"
    return default.upper()


def hex_to_rgb(value: Any, default: str = "#000000") -> tuple[int, int, int]:
    value = normalize_hex(value, default)
    return tuple(int(value[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def _clamp_float(value: Any, low: float, high: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return max(low, min(high, number))


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


@dataclass
class WallpaperConfig:
    text: str = "心有山海，静而无边。"
    signature: str = ""
    font_key: str = "yahei"
    custom_font_path: str = ""
    font_scale: float = 5.2
    line_spacing: float = 1.55
    alignment: str = "center"
    vertical: float = 50.0
    shadow: bool = True

    theme_name: str = "墨夜"
    color_top: str = THEMES["墨夜"]["top"]
    color_bottom: str = THEMES["墨夜"]["bottom"]
    text_color: str = THEMES["墨夜"]["text"]
    accent_color: str = THEMES["墨夜"]["accent"]
    background_style: str = "gradient"  # gradient, solid, image
    background_image: str = ""
    image_dim: int = 45

    output_width: int = get_primary_screen_size()[0]
    output_height: int = get_primary_screen_size()[1]
    wallpaper_fit: str = "fill"

    def normalized(self) -> "WallpaperConfig":
        self.text = str(self.text)[:4000]
        self.signature = str(self.signature)[:120]
        if self.font_key not in {item[0] for item in FONT_CHOICES}:
            self.font_key = "yahei"
        self.custom_font_path = str(self.custom_font_path or "")
        self.font_scale = _clamp_float(self.font_scale, 2.0, 12.0, 5.2)
        self.line_spacing = _clamp_float(self.line_spacing, 1.0, 2.4, 1.55)
        if self.alignment not in ALIGNMENTS:
            self.alignment = "center"
        self.vertical = _clamp_float(self.vertical, 10.0, 90.0, 50.0)
        self.shadow = bool(self.shadow)
        if self.theme_name not in THEMES and self.theme_name != "自定义":
            self.theme_name = "墨夜"
        self.color_top = normalize_hex(self.color_top, THEMES["墨夜"]["top"])
        self.color_bottom = normalize_hex(self.color_bottom, THEMES["墨夜"]["bottom"])
        self.text_color = normalize_hex(self.text_color, THEMES["墨夜"]["text"])
        self.accent_color = normalize_hex(self.accent_color, THEMES["墨夜"]["accent"])
        if self.background_style not in {"gradient", "solid", "image"}:
            self.background_style = "gradient"
        self.background_image = str(self.background_image or "")
        self.image_dim = _clamp_int(self.image_dim, 0, 90, 45)
        self.output_width = _clamp_int(self.output_width, 256, 7680, 2560)
        self.output_height = _clamp_int(self.output_height, 256, 7680, 1600)
        if self.wallpaper_fit not in {"fill", "fit", "center", "stretch"}:
            self.wallpaper_fit = "fill"
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "WallpaperConfig":
        if not isinstance(data, dict):
            return cls()
        allowed = {item.name for item in fields(cls)}
        values = {key: value for key, value in data.items() if key in allowed}
        try:
            return cls(**values).normalized()
        except (TypeError, ValueError):
            return cls()


def validate_export_size(width: int, height: int) -> None:
    if not (256 <= width <= 7680 and 256 <= height <= 7680):
        raise ValueError("宽度和高度需在 256–7680 像素之间。")
    if width * height > 40_000_000:
        raise ValueError("图片总像素不能超过 4000 万，请适当减小宽高。")


def _load_font(size: int, font_key: str, custom_font_path: str = "") -> ImageFont.FreeTypeFont:
    candidates: list[Path] = []
    if custom_font_path:
        candidates.append(Path(custom_font_path))
    for key, _display, filename in FONT_CHOICES:
        if key == font_key:
            candidates.insert(0, FONT_DIR / filename)
            break
    # Fallbacks if the selected font was removed from Windows.
    candidates.extend(FONT_DIR / filename for _key, _display, filename in FONT_CHOICES)

    for path in candidates:
        try:
            if path.is_file():
                return ImageFont.truetype(str(path), size=size)
        except (OSError, ValueError):
            continue

    try:
        return ImageFont.load_default(size=size)  # type: ignore[return-value]
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()  # type: ignore[return-value]


TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['’._\-][A-Za-z0-9]+)*|[ \t]+|.", re.DOTALL)
CLOSING_PUNCTUATION = set("，。！？；：、）》」』】”’…,.!?;:)]}")


def _wrap_line(line: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    if not line:
        return [""]

    tokens = TOKEN_RE.findall(line.replace("\t", "    "))
    lines: list[str] = []
    current = ""

    def width(value: str) -> float:
        return font.getlength(value)

    for token in tokens:
        if token.isspace() and not current:
            continue

        if current and width(current + token) > max_width:
            # Avoid moving common closing punctuation to the start of a line.
            if token in CLOSING_PUNCTUATION and width(current + token) <= max_width * 1.06:
                current += token
                continue
            lines.append(current.rstrip())
            current = ""
            if token.isspace():
                continue

        if width(token) <= max_width:
            current += token
            continue

        # A single very long English word still needs to be split.
        for char in token:
            if current and width(current + char) > max_width:
                lines.append(current.rstrip())
                current = ""
            current += char

    if current or not lines:
        lines.append(current.rstrip())
    return lines


@dataclass
class TextLayout:
    entries: list[tuple[str, float]]
    font: ImageFont.FreeTypeFont
    signature_font: ImageFont.FreeTypeFont
    font_size: int
    x: float
    top: float
    anchor: str
    main_height: float
    signature_gap: float
    signature_height: float
    signature: str
    accent_length: float
    accent_thickness: int

    @property
    def total_height(self) -> float:
        signature_part = self.signature_gap + self.signature_height if self.signature else 0
        return self.main_height + signature_part


def _build_layout(config: WallpaperConfig, width: int, height: int) -> TextLayout:
    margin = width * (0.10 if config.alignment != "center" else 0.11)
    max_text_width = width - margin * 2
    size = max(8, int(width * config.font_scale / 100))
    minimum_size = max(7, int(width * 0.0105))

    while True:
        font = _load_font(size, config.font_key, config.custom_font_path)
        line_height = size * config.line_spacing
        entries: list[tuple[str, float]] = []
        paragraphs = config.text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

        for paragraph in paragraphs:
            wrapped = _wrap_line(paragraph.strip(), font, max_text_width)
            for line in wrapped:
                entries.append((line, line_height if line else line_height * 0.55))

        if not entries:
            entries = [("", line_height)]

        main_height = sum(entry_height for _line, entry_height in entries)
        signature = config.signature.strip()
        signature_size = max(7, int(size * 0.38))
        signature_font = _load_font(signature_size, config.font_key, config.custom_font_path)
        signature_gap = size * 0.80
        signature_height = signature_size * 1.55
        total_height = main_height + (signature_gap + signature_height if signature else 0)

        if total_height <= height * 0.76 or size <= minimum_size:
            break
        new_size = max(minimum_size, int(size * 0.94))
        if new_size == size:
            break
        size = new_size

    if config.alignment == "left":
        x = margin
        anchor = "lm"
    elif config.alignment == "right":
        x = width - margin
        anchor = "rm"
    else:
        x = width / 2
        anchor = "mm"

    wanted_top = height * config.vertical / 100 - total_height / 2
    low_top = height * 0.10
    high_top = height * 0.90 - total_height
    if high_top >= low_top:
        top = max(low_top, min(wanted_top, high_top))
    else:
        top = max(height * 0.06, wanted_top)

    return TextLayout(
        entries=entries,
        font=font,
        signature_font=signature_font,
        font_size=size,
        x=x,
        top=top,
        anchor=anchor,
        main_height=main_height,
        signature_gap=signature_gap,
        signature_height=signature_height,
        signature=signature,
        accent_length=max(18, size * 1.35),
        accent_thickness=max(2, int(size * 0.035)),
    )


def _draw_text_layer(
    size: tuple[int, int],
    config: WallpaperConfig,
    layout: TextLayout,
    *,
    main_fill: tuple[int, int, int, int],
    signature_fill: tuple[int, int, int, int],
    accent_fill: tuple[int, int, int, int],
    dy: int = 0,
) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    y = layout.top + dy

    for line, line_height in layout.entries:
        if line:
            draw.text(
                (layout.x, y + line_height / 2),
                line,
                font=layout.font,
                fill=main_fill,
                anchor=layout.anchor,
            )
        y += line_height

    if layout.signature:
        line_y = y + layout.signature_gap * 0.42 + dy
        if config.alignment == "left":
            x0, x1 = layout.x, layout.x + layout.accent_length
        elif config.alignment == "right":
            x0, x1 = layout.x - layout.accent_length, layout.x
        else:
            x0, x1 = layout.x - layout.accent_length / 2, layout.x + layout.accent_length / 2
        thickness = layout.accent_thickness
        draw.rounded_rectangle(
            (x0, line_y - thickness / 2, x1, line_y + thickness / 2),
            radius=thickness / 2,
            fill=accent_fill,
        )
        signature_y = y + layout.signature_gap + layout.signature_height / 2 + dy
        draw.text(
            (layout.x, signature_y),
            layout.signature,
            font=layout.signature_font,
            fill=signature_fill,
            anchor=layout.anchor,
        )

    return layer


def _vertical_gradient(
    width: int, height: int, top_color: str, bottom_color: str
) -> Image.Image:
    top = hex_to_rgb(top_color)
    bottom = hex_to_rgb(bottom_color)
    strip = Image.new("RGB", (1, 256))
    pixels = strip.load()
    for index in range(256):
        t = index / 255
        # A slightly eased interpolation keeps the middle from looking muddy.
        eased = t * t * (3 - 2 * t)
        pixels[0, index] = tuple(round(a + (b - a) * eased) for a, b in zip(top, bottom))
    return strip.resize((width, height), Image.Resampling.BICUBIC).convert("RGBA")


def _add_soft_glow(image: Image.Image, accent: str) -> None:
    width, height = image.size
    small = 192
    glow = Image.new("RGBA", (small, small), (0, 0, 0, 0))
    pixels = glow.load()
    rgb = hex_to_rgb(accent)
    for y in range(small):
        for x in range(small):
            dx = (x / (small - 1) - 0.5) / 0.62
            dy = (y / (small - 1) - 0.5) / 0.62
            distance = math.sqrt(dx * dx + dy * dy)
            intensity = max(0.0, 1.0 - distance)
            alpha = int(46 * intensity**2.2)
            if alpha:
                pixels[x, y] = (*rgb, alpha)
    glow_size = max(64, int(width * 0.72))
    glow = glow.resize((glow_size, glow_size), Image.Resampling.BICUBIC)
    image.alpha_composite(glow, (max(0, width - glow_size), 0))


def _image_background(config: WallpaperConfig, width: int, height: int) -> Image.Image:
    path = Path(config.background_image)
    if not path.is_file():
        return _vertical_gradient(width, height, config.color_top, config.color_bottom)
    try:
        with Image.open(path) as source:
            source = ImageOps.exif_transpose(source).convert("RGB")
            background = ImageOps.fit(
                source,
                (width, height),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            ).convert("RGBA")
    except (OSError, ValueError):
        return _vertical_gradient(width, height, config.color_top, config.color_bottom)

    opacity = round(255 * config.image_dim / 100)
    if opacity > 0:
        overlay = Image.new("RGBA", (width, height), (3, 7, 18, opacity))
        background.alpha_composite(overlay)
    return background


def render_wallpaper(
    config: WallpaperConfig,
    width: int | None = None,
    height: int | None = None,
) -> Image.Image:
    """Render and return an RGB image.

    width/height overrides are used for the small on-screen preview; exports
    normally use config.output_width and config.output_height.
    """

    cfg = config.normalized()
    output_width = int(width or cfg.output_width)
    output_height = int(height or cfg.output_height)
    if output_width < 32 or output_height < 32:
        raise ValueError("预览尺寸过小。")

    if cfg.background_style == "image" and cfg.background_image:
        image = _image_background(cfg, output_width, output_height)
    elif cfg.background_style == "solid":
        image = Image.new("RGBA", (output_width, output_height), (*hex_to_rgb(cfg.color_top), 255))
    else:
        image = _vertical_gradient(
            output_width, output_height, cfg.color_top, cfg.color_bottom
        )

    if cfg.background_style != "image":
        _add_soft_glow(image, cfg.accent_color)

    layout = _build_layout(cfg, output_width, output_height)
    text_rgb = hex_to_rgb(cfg.text_color)
    accent_rgb = hex_to_rgb(cfg.accent_color)

    if cfg.shadow:
        shadow = _draw_text_layer(
            (output_width, output_height),
            cfg,
            layout,
            main_fill=(0, 0, 0, 150),
            signature_fill=(0, 0, 0, 110),
            accent_fill=(0, 0, 0, 100),
            dy=max(1, int(output_width * 0.0025)),
        )
        shadow = shadow.filter(
            ImageFilter.GaussianBlur(radius=max(0.8, output_width * 0.0045))
        )
        image.alpha_composite(shadow)

    text_layer = _draw_text_layer(
        (output_width, output_height),
        cfg,
        layout,
        main_fill=(*text_rgb, 255),
        signature_fill=(*text_rgb, 205),
        accent_fill=(*accent_rgb, 255),
    )
    image.alpha_composite(text_layer)
    return image.convert("RGB")
def save_wallpaper(config: WallpaperConfig, destination: str | Path) -> Path:
    cfg = config.normalized()
    validate_export_size(cfg.output_width, cfg.output_height)
    path = Path(destination).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    image = render_wallpaper(cfg)

    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        if suffix == ".jpeg":
            path = path.with_suffix(".jpg")
        image.save(path, format="JPEG", quality=95, subsampling=0, optimize=True)
    elif suffix == ".png" or not suffix:
        path = path.with_suffix(".png")
        image.save(path, format="PNG", optimize=True)
    else:
        raise ValueError("请选择 PNG 或 JPG 格式。")
    return path


def config_with_size(config: WallpaperConfig, width: int, height: int) -> WallpaperConfig:
    return replace(config, output_width=width, output_height=height)
