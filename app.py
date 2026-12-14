"""Tkinter desktop UI for the quote wallpaper studio."""

from __future__ import annotations

import ctypes
import json
import math
import os
import sys
import tkinter as tk
import winreg
from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import Callable

from PIL import Image, ImageDraw, ImageTk

from wallpaper_renderer import (
    FONT_CHOICES,
    THEMES,
    WallpaperConfig,
    get_primary_screen_size,
    hex_to_rgb,
    ratio_presets,
    render_wallpaper,
    save_wallpaper,
    validate_export_size,
)
from wallpaper_setter import FIT_STYLES, set_windows_wallpaper


APP_NAME = "座右铭壁纸工作室"
APP_ACCENT = "#6366F1"
APP_ACCENT_DARK = "#4F46E5"
APP_BG = "#F3F4F6"
CARD_BG = "#FFFFFF"
BORDER = "#E5E7EB"
TEXT = "#111827"
MUTED = "#6B7280"
PREVIEW_BG = "#0B0D12"

FONT_DISPLAY_TO_KEY = {display: key for key, display, _filename in FONT_CHOICES}
FONT_KEY_TO_DISPLAY = {key: display for key, display, _filename in FONT_CHOICES}
ALIGNMENT_DISPLAY = {"center": "居中", "left": "左对齐", "right": "右对齐"}
ALIGNMENT_FROM_DISPLAY = {value: key for key, value in ALIGNMENT_DISPLAY.items()}
BACKGROUND_DISPLAY = {"gradient": "渐变", "solid": "纯色", "image": "背景图片"}
BACKGROUND_FROM_DISPLAY = {value: key for key, value in BACKGROUND_DISPLAY.items()}


def enable_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def settings_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / ".config"
    return base / "MotivationalWallpaperStudio" / "settings.json"


def pictures_directory() -> Path:
    if os.name == "nt":
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as key:
                value, _kind = winreg.QueryValueEx(key, "My Pictures")
                candidate = Path(os.path.expandvars(str(value)))
                if candidate.is_dir():
                    return candidate
        except (OSError, ValueError):
            pass
    candidate = Path.home() / "Pictures"
    return candidate if candidate.is_dir() else Path.home()


def common_aspect_ratio(width: int, height: int) -> str:
    value = width / height
    common = [
        (16 / 9, "16:9"),
        (16 / 10, "16:10"),
        (21 / 9, "21:9"),
        (4 / 3, "4:3"),
        (3 / 2, "3:2"),
        (9 / 16, "9:16"),
        (9 / 19.5, "19.5:9"),
        (3 / 4, "3:4"),
        (1.0, "1:1"),
    ]
    for ratio, label in common:
        if abs(value - ratio) < 0.012:
            return label
    divisor = math.gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def contrasting_text_color(hex_color: str) -> str:
    red, green, blue = hex_to_rgb(hex_color)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "#111827" if luminance > 150 else "#F9FAFB"


class ScrollableFrame(ttk.Frame):
    def __init__(self, master: tk.Misc, width: int, **kwargs):
        super().__init__(master, style="Card.TFrame", **kwargs)
        self.canvas = tk.Canvas(
            self,
            bg=CARD_BG,
            bd=0,
            highlightthickness=0,
            width=width,
        )
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.inner = ttk.Frame(self.canvas, style="Card.TFrame", padding=(20, 18, 14, 24))
        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.window_id, width=event.width)

    def bind_mousewheel(self) -> None:
        def on_wheel(event: tk.Event) -> str:
            delta = getattr(event, "delta", 0)
            if delta:
                self.canvas.yview_scroll(int(-delta / 120) or (-1 if delta > 0 else 1), "units")
            return "break"

        widgets = [self.canvas, self.inner]
        # Recurse into every descendant so the wheel works over labels and rows.
        def collect(widget: tk.Misc) -> None:
            for child in widget.winfo_children():
                widgets.append(child)
                collect(child)

        collect(self.inner)
        for widget in widgets:
            widget.bind("<MouseWheel>", on_wheel, add="+")


class WallpaperStudio:
    def __init__(self, root: tk.Tk):
        self.root = root
        self._loading = True
        self._preview_after: str | None = None
        self._save_after: str | None = None
        self._preview_photo: ImageTk.PhotoImage | None = None
        self._theme_buttons: dict[str, tk.Button] = {}
        self._color_buttons: dict[str, tk.Button] = {}
        self._last_wallpaper_path: Path | None = None

        self.config_data = self._load_config()
        self.scale = self._detect_ui_scale()
        self._configure_window()
        self._configure_styles()
        self._make_icon()
        self._build_ui()
        self._refresh_theme_buttons()
        self._refresh_color_buttons()
        self._refresh_background_controls()
        self._update_size_info()
        self._select_preset_for_dimensions()
        self._update_text_count()
        self._loading = False

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(120, self._render_preview)

    # ------------------------------------------------------------------ setup
    def _load_config(self) -> WallpaperConfig:
        path = settings_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return WallpaperConfig.from_dict(data)
        except (OSError, ValueError, TypeError):
            pass
        return WallpaperConfig()

    def _detect_ui_scale(self) -> float:
        try:
            hwnd = self.root.winfo_id()
            dpi = ctypes.windll.user32.GetDpiForWindow(hwnd)
            if not dpi:
                dpi = ctypes.windll.user32.GetDpiForSystem()
            if dpi:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
                return max(1.0, min(2.5, dpi / 96.0))
        except (AttributeError, OSError, tk.TclError):
            pass
        return 1.0

    def s(self, value: int | float) -> int:
        return round(value * self.scale)

    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=APP_BG)
        width = self.s(1320)
        height = self.s(860)
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        width = min(width, int(screen_w * 0.94))
        height = min(height, int(screen_h * 0.92))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2 - self.s(10))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(self.s(1080), self.s(700))

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        ui_font = ("Microsoft YaHei UI", 10)
        style.configure(".", font=ui_font, background=CARD_BG, foreground=TEXT)
        style.configure("TFrame", background=CARD_BG)
        style.configure("Card.TFrame", background=CARD_BG)
        style.configure("App.TFrame", background=APP_BG)
        style.configure("Header.TFrame", background=CARD_BG)
        style.configure("TLabel", background=CARD_BG, foreground=TEXT)
        style.configure("Muted.TLabel", background=CARD_BG, foreground=MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("Hint.TLabel", background=CARD_BG, foreground=MUTED, font=("Microsoft YaHei UI", 9), wraplength=self.s(330))
        style.configure("Section.TLabel", background=CARD_BG, foreground=TEXT, font=("Microsoft YaHei UI", 12, "bold"))
        style.configure("Subsection.TLabel", background=CARD_BG, foreground=TEXT, font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Title.TLabel", background=CARD_BG, foreground=TEXT, font=("Microsoft YaHei UI", 18, "bold"))
        style.configure("Subtitle.TLabel", background=CARD_BG, foreground=MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("Preview.TLabel", background=PREVIEW_BG, foreground="#F9FAFB", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("PreviewMuted.TLabel", background=PREVIEW_BG, foreground="#8B93A7", font=("Microsoft YaHei UI", 9))

        style.configure("TNotebook", background=CARD_BG, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            padding=(self.s(19), self.s(10)),
            background=CARD_BG,
            foreground=MUTED,
            font=("Microsoft YaHei UI", 10),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            foreground=[("selected", APP_ACCENT), ("active", TEXT)],
            background=[("selected", CARD_BG), ("active", "#F8FAFC")],
        )

        style.configure(
            "TEntry",
            padding=(self.s(9), self.s(7)),
            fieldbackground="#FAFAFB",
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
        )
        style.configure(
            "TCombobox",
            padding=(self.s(8), self.s(6)),
            fieldbackground="#FAFAFB",
            background="#FAFAFB",
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
        )
        style.map("TCombobox", fieldbackground=[("readonly", "#FAFAFB")])
        style.configure(
            "TScale",
            background=CARD_BG,
            troughcolor="#E5E7EB",
            bordercolor=CARD_BG,
            lightcolor=APP_ACCENT,
            darkcolor=APP_ACCENT,
        )
        style.configure("TCheckbutton", background=CARD_BG, foreground=TEXT)
        style.map("TCheckbutton", background=[("active", CARD_BG)])

        style.configure(
            "TButton",
            padding=(self.s(13), self.s(9)),
            font=("Microsoft YaHei UI", 10),
            borderwidth=0,
            focusthickness=0,
        )
        style.configure(
            "Secondary.TButton",
            background="#EEF2FF",
            foreground=APP_ACCENT_DARK,
            bordercolor="#EEF2FF",
        )
        style.map(
            "Secondary.TButton",
            background=[("active", "#E0E7FF"), ("pressed", "#C7D2FE")],
            foreground=[("disabled", "#9CA3AF")],
        )
        style.configure(
            "Primary.TButton",
            background=APP_ACCENT,
            foreground="#FFFFFF",
            bordercolor=APP_ACCENT,
            font=("Microsoft YaHei UI", 10, "bold"),
            padding=(self.s(15), self.s(11)),
        )
        style.map(
            "Primary.TButton",
            background=[("active", APP_ACCENT_DARK), ("pressed", "#4338CA"), ("disabled", "#C7D2FE")],
            foreground=[("disabled", "#EEF2FF")],
        )
        style.configure(
            "Compact.TButton",
            padding=(self.s(10), self.s(6)),
            font=("Microsoft YaHei UI", 9),
        )

    def _make_icon(self) -> None:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((2, 2, 62, 62), radius=16, fill=APP_ACCENT)
        draw.rounded_rectangle((16, 19, 48, 24), radius=2.5, fill="#FFFFFF")
        draw.rounded_rectangle((16, 31, 40, 36), radius=2.5, fill="#FFFFFF")
        draw.rounded_rectangle((16, 43, 31, 47), radius=2, fill="#C7D2FE")
        self.icon_photo = ImageTk.PhotoImage(image)
        self.root.iconphoto(True, self.icon_photo)

    # --------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        self.root.rowconfigure(2, weight=1)
        self.root.columnconfigure(0, weight=1)

        header = ttk.Frame(self.root, style="Header.TFrame", padding=(self.s(26), self.s(15)))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        title_box = ttk.Frame(header, style="Header.TFrame")
        title_box.grid(row=0, column=0, sticky="w")
        ttk.Label(title_box, text="座右铭壁纸", style="Title.TLabel").pack(side="left")
        ttk.Label(
            title_box,
            text="  把提醒放在每天看见的地方",
            style="Subtitle.TLabel",
        ).pack(side="left", padx=(self.s(10), 0), pady=(self.s(7), 0))

        self.save_state_var = tk.StringVar(value="更改自动保存")
        ttk.Label(header, textvariable=self.save_state_var, style="Subtitle.TLabel").grid(
            row=0, column=1, sticky="e"
        )
        ttk.Separator(self.root, orient="horizontal").grid(row=1, column=0, sticky="ew")

        content = ttk.Frame(self.root, style="App.TFrame")
        content.grid(row=2, column=0, sticky="nsew")
        content.rowconfigure(0, weight=1)
        content.columnconfigure(2, weight=1)

        left = ttk.Frame(content, style="Card.TFrame", width=self.s(420))
        left.grid(row=0, column=0, sticky="ns")
        left.grid_propagate(False)
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)

        notebook = ttk.Notebook(left)
        notebook.grid(row=0, column=0, sticky="nsew", padx=(self.s(10), self.s(10)), pady=(self.s(8), 0))

        self.text_tab = ScrollableFrame(notebook, width=self.s(380))
        self.background_tab = ScrollableFrame(notebook, width=self.s(380))
        self.size_tab = ScrollableFrame(notebook, width=self.s(380))
        notebook.add(self.text_tab, text="文字")
        notebook.add(self.background_tab, text="背景")
        notebook.add(self.size_tab, text="尺寸")

        self._build_text_tab(self.text_tab.inner)
        self._build_background_tab(self.background_tab.inner)
        self._build_size_tab(self.size_tab.inner)

        actions = ttk.Frame(left, style="Card.TFrame", padding=(self.s(20), self.s(10), self.s(20), self.s(17)))
        actions.grid(row=1, column=0, sticky="ew")
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=1)
        self.status_var = tk.StringVar(value="准备就绪")
        ttk.Label(actions, textvariable=self.status_var, style="Muted.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, self.s(8))
        )
        self.export_button = ttk.Button(
            actions, text="导出图片", style="Secondary.TButton", command=self._export_image
        )
        self.export_button.grid(row=1, column=0, sticky="ew", padx=(0, self.s(8)))
        self.apply_button = ttk.Button(
            actions, text="设为 Windows 壁纸", style="Primary.TButton", command=self._set_wallpaper
        )
        self.apply_button.grid(row=1, column=1, sticky="ew")

        ttk.Separator(content, orient="vertical").grid(row=0, column=1, sticky="ns")
        self._build_preview(content)

        for tab in (self.text_tab, self.background_tab, self.size_tab):
            tab.bind_mousewheel()

    def _build_preview(self, parent: ttk.Frame) -> None:
        preview = tk.Frame(parent, bg=PREVIEW_BG)
        preview.grid(row=0, column=2, sticky="nsew")
        preview.rowconfigure(1, weight=1)
        preview.columnconfigure(0, weight=1)

        top = tk.Frame(preview, bg=PREVIEW_BG)
        top.grid(row=0, column=0, sticky="ew", padx=self.s(28), pady=(self.s(20), self.s(4)))
        top.columnconfigure(0, weight=1)
        tk.Label(
            top,
            text="效果预览",
            bg=PREVIEW_BG,
            fg="#F9FAFB",
            font=("Microsoft YaHei UI", 11, "bold"),
        ).grid(row=0, column=0, sticky="w")
        self.preview_meta_var = tk.StringVar(value="")
        tk.Label(
            top,
            textvariable=self.preview_meta_var,
            bg=PREVIEW_BG,
            fg="#8B93A7",
            font=("Microsoft YaHei UI", 9),
        ).grid(row=0, column=1, sticky="e")

        self.preview_canvas = tk.Canvas(
            preview, bg=PREVIEW_BG, highlightthickness=0, bd=0
        )
        self.preview_canvas.grid(row=1, column=0, sticky="nsew", padx=self.s(24), pady=self.s(12))
        self.preview_canvas.bind("<Configure>", self._on_preview_configure)

        footer = tk.Frame(preview, bg=PREVIEW_BG)
        footer.grid(row=2, column=0, sticky="ew", padx=self.s(28), pady=(0, self.s(18)))
        tk.Label(
            footer,
            text="预览按比例缩放；导出使用所选尺寸的原始分辨率。",
            bg=PREVIEW_BG,
            fg="#737B90",
            font=("Microsoft YaHei UI", 9),
        ).pack(side="left")
        tk.Label(
            footer,
            text="PNG / JPG",
            bg=PREVIEW_BG,
            fg="#737B90",
            font=("Microsoft YaHei UI", 9),
        ).pack(side="right")

    def _section_heading(self, parent: ttk.Frame, title: str, hint: str | None = None) -> None:
        ttk.Label(parent, text=title, style="Section.TLabel").pack(anchor="w")
        if hint:
            ttk.Label(parent, text=hint, style="Hint.TLabel").pack(anchor="w", pady=(self.s(5), self.s(12)))

    def _label(self, parent: ttk.Frame, text: str, top: int = 12) -> None:
        ttk.Label(parent, text=text, style="Muted.TLabel").pack(
            anchor="w", pady=(self.s(top), self.s(6))
        )

    def _build_text_tab(self, parent: ttk.Frame) -> None:
        self._section_heading(parent, "提醒自己的话", "支持手动换行；文字过长时会自动缩小，以完整显示。")

        text_border = tk.Frame(
            parent,
            bg=BORDER,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=APP_ACCENT,
        )
        text_border.pack(fill="x")
        self.text_widget = tk.Text(
            text_border,
            height=5,
            wrap="word",
            relief="flat",
            bd=0,
            padx=self.s(11),
            pady=self.s(10),
            bg="#FAFAFB",
            fg=TEXT,
            insertbackground=APP_ACCENT,
            selectbackground="#C7D2FE",
            font=("Microsoft YaHei UI", 11),
            undo=True,
            maxundo=50,
        )
        self.text_widget.pack(fill="x", padx=1, pady=1)
        self.text_widget.insert("1.0", self.config_data.text)
        self.text_widget.bind("<KeyRelease>", self._text_changed)

        count_row = ttk.Frame(parent, style="Card.TFrame")
        count_row.pack(fill="x", pady=(self.s(4), 0))
        self.text_count_var = tk.StringVar()
        ttk.Label(count_row, textvariable=self.text_count_var, style="Muted.TLabel").pack(side="right")

        self._label(parent, "署名 / 出处", top=10)
        self.signature_var = tk.StringVar(value=self.config_data.signature)
        signature_entry = ttk.Entry(parent, textvariable=self.signature_var)
        signature_entry.pack(fill="x")
        self.signature_var.trace_add("write", self._on_simple_change)

        self._label(parent, "字体")
        self.font_var = tk.StringVar(value=FONT_KEY_TO_DISPLAY.get(self.config_data.font_key, "微软雅黑"))
        font_combo = ttk.Combobox(
            parent,
            textvariable=self.font_var,
            values=[display for _key, display, _filename in FONT_CHOICES],
            state="readonly",
        )
        font_combo.pack(fill="x")
        font_combo.bind("<<ComboboxSelected>>", lambda _event: self._changed())

        self.font_size_var = tk.DoubleVar(value=self.config_data.font_scale)
        self.line_spacing_var = tk.DoubleVar(value=self.config_data.line_spacing)
        self.vertical_var = tk.DoubleVar(value=self.config_data.vertical)

        self._add_scale(
            parent,
            "文字大小",
            self.font_size_var,
            2.5,
            10.0,
            lambda value: f"{value:.1f}%",
        )
        self._add_scale(
            parent,
            "行距",
            self.line_spacing_var,
            1.0,
            2.2,
            lambda value: f"{value:.2f}×",
        )
        self._add_scale(
            parent,
            "上下位置",
            self.vertical_var,
            10.0,
            90.0,
            lambda value: f"{value:.0f}%",
        )

        self._label(parent, "对齐方式")
        self.alignment_var = tk.StringVar(
            value=ALIGNMENT_DISPLAY.get(self.config_data.alignment, "居中")
        )
        alignment_combo = ttk.Combobox(
            parent,
            textvariable=self.alignment_var,
            values=list(ALIGNMENT_DISPLAY.values()),
            state="readonly",
        )
        alignment_combo.pack(fill="x")
        alignment_combo.bind("<<ComboboxSelected>>", lambda _event: self._changed())

        self.shadow_var = tk.BooleanVar(value=self.config_data.shadow)
        ttk.Checkbutton(
            parent,
            text="为文字添加柔和阴影",
            variable=self.shadow_var,
            command=self._changed,
        ).pack(anchor="w", pady=(self.s(16), 0))

    def _add_scale(
        self,
        parent: ttk.Frame,
        label: str,
        variable: tk.DoubleVar,
        minimum: float,
        maximum: float,
        formatter: Callable[[float], str],
    ) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=(self.s(13), self.s(2)))
        ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
        value_label = ttk.Label(row, text=formatter(variable.get()), style="Muted.TLabel")
        value_label.pack(side="right")

        def command(raw: str) -> None:
            value = float(raw)
            value_label.configure(text=formatter(value))
            self._changed()

        scale = ttk.Scale(
            parent,
            from_=minimum,
            to=maximum,
            variable=variable,
            command=command,
        )
        scale.pack(fill="x", pady=(self.s(3), 0))

    def _build_background_tab(self, parent: ttk.Frame) -> None:
        self._section_heading(parent, "配色主题", "选择一组现成配色，或点击下方颜色自行调整。")
        grid = ttk.Frame(parent, style="Card.TFrame")
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="theme")
        grid.columnconfigure(1, weight=1, uniform="theme")

        for index, (name, theme) in enumerate(THEMES.items()):
            button = tk.Button(
                grid,
                text=name,
                bg=theme["bottom"],
                fg=contrasting_text_color(theme["bottom"]),
                activebackground=theme["top"],
                activeforeground=contrasting_text_color(theme["top"]),
                relief="flat",
                bd=0,
                highlightthickness=2,
                highlightbackground=BORDER,
                highlightcolor=APP_ACCENT,
                font=("Microsoft YaHei UI", 10, "bold"),
                cursor="hand2",
                padx=self.s(8),
                pady=self.s(11),
                command=lambda theme_name=name: self._choose_theme(theme_name),
            )
            button.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=(0 if index % 2 == 0 else self.s(8), self.s(8) if index % 2 == 0 else 0),
                pady=(0, self.s(8)),
            )
            self._theme_buttons[name] = button

        self._label(parent, "自定义颜色", top=12)
        colors = ttk.Frame(parent, style="Card.TFrame")
        colors.pack(fill="x")
        colors.columnconfigure(0, weight=1, uniform="color")
        colors.columnconfigure(1, weight=1, uniform="color")
        color_fields = [
            ("color_top", "上方颜色"),
            ("color_bottom", "下方颜色"),
            ("text_color", "文字颜色"),
            ("accent_color", "点缀颜色"),
        ]
        for index, (key, label) in enumerate(color_fields):
            button = tk.Button(
                colors,
                text=label,
                relief="flat",
                bd=0,
                highlightthickness=1,
                highlightbackground=BORDER,
                font=("Microsoft YaHei UI", 9),
                cursor="hand2",
                padx=self.s(6),
                pady=self.s(8),
                command=lambda color_key=key, color_label=label: self._pick_color(color_key, color_label),
            )
            button.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=(0 if index % 2 == 0 else self.s(8), self.s(8) if index % 2 == 0 else 0),
                pady=(0, self.s(8)),
            )
            self._color_buttons[key] = button

        self._label(parent, "背景类型", top=12)
        self.background_style_var = tk.StringVar(
            value=BACKGROUND_DISPLAY.get(self.config_data.background_style, "渐变")
        )
        style_combo = ttk.Combobox(
            parent,
            textvariable=self.background_style_var,
            values=list(BACKGROUND_DISPLAY.values()),
            state="readonly",
        )
        style_combo.pack(fill="x")
        style_combo.bind("<<ComboboxSelected>>", self._on_background_style_selected)

        self._label(parent, "自己的图片", top=14)
        image_buttons = ttk.Frame(parent, style="Card.TFrame")
        image_buttons.pack(fill="x")
        ttk.Button(
            image_buttons,
            text="选择图片…",
            style="Compact.TButton",
            command=self._choose_background_image,
        ).pack(side="left")
        ttk.Button(
            image_buttons,
            text="移除",
            style="Compact.TButton",
            command=self._remove_background_image,
        ).pack(side="left", padx=(self.s(8), 0))
        self.image_name_var = tk.StringVar(value="")
        ttk.Label(
            parent,
            textvariable=self.image_name_var,
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(self.s(7), 0))

        self.image_dim_var = tk.DoubleVar(value=self.config_data.image_dim)
        self._add_scale(
            parent,
            "图片遮罩浓度",
            self.image_dim_var,
            0,
            90,
            lambda value: f"{value:.0f}%",
        )
        ttk.Label(
            parent,
            text="使用照片背景时，提高遮罩浓度可让文字更清晰。",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(self.s(10), 0))

    def _build_size_tab(self, parent: ttk.Frame) -> None:
        screen_w, screen_h = get_primary_screen_size()
        self._section_heading(
            parent,
            "画面比例与分辨率",
            f"已识别当前主屏为 {screen_w}×{screen_h}。手机比例也可以导出后传到手机使用。",
        )

        self.ratio_var = tk.StringVar()
        self.presets = ratio_presets()
        ratio_combo = ttk.Combobox(
            parent,
            textvariable=self.ratio_var,
            values=[name for name, _w, _h in self.presets],
            state="readonly",
        )
        ratio_combo.pack(fill="x")
        ratio_combo.bind("<<ComboboxSelected>>", self._on_ratio_selected)
        self.ratio_combo = ratio_combo

        self._label(parent, "自定义输出尺寸", top=18)
        size_row = ttk.Frame(parent, style="Card.TFrame")
        size_row.pack(fill="x")
        size_row.columnconfigure(0, weight=1)
        size_row.columnconfigure(2, weight=1)
        self.width_var = tk.StringVar(value=str(self.config_data.output_width))
        self.height_var = tk.StringVar(value=str(self.config_data.output_height))
        self.width_entry = ttk.Entry(size_row, textvariable=self.width_var, justify="center")
        self.width_entry.grid(row=0, column=0, sticky="ew")
        ttk.Label(size_row, text="×", style="Muted.TLabel").grid(
            row=0, column=1, padx=self.s(9)
        )
        self.height_entry = ttk.Entry(size_row, textvariable=self.height_var, justify="center")
        self.height_entry.grid(row=0, column=2, sticky="ew")

        buttons = ttk.Frame(parent, style="Card.TFrame")
        buttons.pack(fill="x", pady=(self.s(9), 0))
        ttk.Button(
            buttons,
            text="交换宽高",
            style="Compact.TButton",
            command=self._swap_dimensions,
        ).pack(side="left")
        ttk.Button(
            buttons,
            text="应用尺寸",
            style="Secondary.TButton",
            command=self._apply_custom_dimensions,
        ).pack(side="right")

        info = tk.Frame(parent, bg="#F5F7FF", highlightbackground="#E0E7FF", highlightthickness=1)
        info.pack(fill="x", pady=(self.s(18), 0))
        self.size_info_var = tk.StringVar()
        tk.Label(
            info,
            textvariable=self.size_info_var,
            bg="#F5F7FF",
            fg=APP_ACCENT_DARK,
            justify="left",
            font=("Microsoft YaHei UI", 10),
            padx=self.s(12),
            pady=self.s(11),
        ).pack(anchor="w")

        self._label(parent, "设为壁纸时的适应方式", top=18)
        self.fit_var = tk.StringVar(
            value=FIT_STYLES.get(self.config_data.wallpaper_fit, FIT_STYLES["fill"])[0]
        )
        fit_combo = ttk.Combobox(
            parent,
            textvariable=self.fit_var,
            values=[item[0] for item in FIT_STYLES.values()],
            state="readonly",
        )
        fit_combo.pack(fill="x")
        fit_combo.bind("<<ComboboxSelected>>", lambda _event: self._schedule_save())

        ttk.Label(
            parent,
            text=(
                "小提示：选择“本机屏幕”并使用“填充”，通常不会裁切；"
                "选择手机比例导出后，可发送到手机并在系统相册中设为壁纸。"
            ),
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(self.s(16), 0))

    # --------------------------------------------------------------- state UI
    def _load_config_into_controls(self) -> None:
        # Kept for symmetry; initial values are assigned while each tab is built.
        pass

    def _refresh_theme_buttons(self) -> None:
        for name, button in self._theme_buttons.items():
            selected = name == self.config_data.theme_name
            button.configure(
                highlightbackground=APP_ACCENT if selected else BORDER,
                highlightthickness=3 if selected else 1,
            )

    def _refresh_color_buttons(self) -> None:
        labels = {
            "color_top": "上方",
            "color_bottom": "下方",
            "text_color": "文字",
            "accent_color": "点缀",
        }
        for key, button in self._color_buttons.items():
            color = getattr(self.config_data, key)
            button.configure(
                bg=color,
                fg=contrasting_text_color(color),
                activebackground=color,
                activeforeground=contrasting_text_color(color),
                text=f"{labels.get(key, key)}\n{color}",
            )

    def _refresh_background_controls(self) -> None:
        if hasattr(self, "background_style_var"):
            self.background_style_var.set(
                BACKGROUND_DISPLAY.get(self.config_data.background_style, "渐变")
            )
        if hasattr(self, "image_name_var"):
            if self.config_data.background_image:
                path = Path(self.config_data.background_image)
                suffix = "" if path.is_file() else "（文件不存在）"
                self.image_name_var.set(f"{path.name}{suffix}")
            else:
                self.image_name_var.set("尚未选择图片；未选择时使用渐变背景。")

    def _update_text_count(self) -> None:
        if not hasattr(self, "text_widget"):
            return
        text = self.text_widget.get("1.0", "end-1c")
        self.text_count_var.set(f"{len(text)} 字")

    def _update_size_info(self) -> None:
        width = self.config_data.output_width
        height = self.config_data.output_height
        ratio = common_aspect_ratio(width, height)
        megapixels = width * height / 1_000_000
        self.size_info_var.set(
            f"{width} × {height} 像素    {ratio}\n约 {megapixels:.1f} 百万像素"
        )
        if hasattr(self, "preview_meta_var"):
            self.preview_meta_var.set(f"{width} × {height}   ·   {ratio}")

    def _select_preset_for_dimensions(self) -> None:
        current_w = self.config_data.output_width
        current_h = self.config_data.output_height
        selection = "自定义尺寸"
        for name, width, height in self.presets:
            if width == current_w and height == current_h:
                selection = name
                break
        self.ratio_var.set(selection)

    # ----------------------------------------------------------------- events
    def _on_simple_change(self, *_args) -> None:
        if not self._loading:
            self._changed()

    def _text_changed(self, _event: tk.Event | None = None) -> None:
        self._update_text_count()
        self._changed()

    def _changed(self) -> None:
        if self._loading:
            return
        self._sync_common_fields()
        self._schedule_preview()
        self._schedule_save()

    def _sync_common_fields(self) -> None:
        cfg = self.config_data
        if hasattr(self, "text_widget"):
            cfg.text = self.text_widget.get("1.0", "end-1c")
        if hasattr(self, "signature_var"):
            cfg.signature = self.signature_var.get()
        if hasattr(self, "font_var"):
            cfg.font_key = FONT_DISPLAY_TO_KEY.get(self.font_var.get(), cfg.font_key)
        if hasattr(self, "font_size_var"):
            cfg.font_scale = self.font_size_var.get()
        if hasattr(self, "line_spacing_var"):
            cfg.line_spacing = self.line_spacing_var.get()
        if hasattr(self, "vertical_var"):
            cfg.vertical = self.vertical_var.get()
        if hasattr(self, "alignment_var"):
            cfg.alignment = ALIGNMENT_FROM_DISPLAY.get(self.alignment_var.get(), cfg.alignment)
        if hasattr(self, "shadow_var"):
            cfg.shadow = self.shadow_var.get()
        if hasattr(self, "background_style_var"):
            cfg.background_style = BACKGROUND_FROM_DISPLAY.get(
                self.background_style_var.get(), cfg.background_style
            )
        if hasattr(self, "image_dim_var"):
            cfg.image_dim = round(self.image_dim_var.get())
        if hasattr(self, "fit_var"):
            selected_fit = self.fit_var.get()
            for key, value in FIT_STYLES.items():
                if value[0] == selected_fit:
                    cfg.wallpaper_fit = key
                    break
        cfg.normalized()

    def _choose_theme(self, name: str) -> None:
        theme = THEMES[name]
        self.config_data.theme_name = name
        self.config_data.color_top = theme["top"]
        self.config_data.color_bottom = theme["bottom"]
        self.config_data.text_color = theme["text"]
        self.config_data.accent_color = theme["accent"]
        self.config_data.background_style = "gradient"
        self._refresh_theme_buttons()
        self._refresh_color_buttons()
        self._refresh_background_controls()
        self._changed()

    def _pick_color(self, key: str, title: str) -> None:
        initial = getattr(self.config_data, key)
        result = colorchooser.askcolor(color=initial, parent=self.root, title=f"选择{title}")
        if not result or not result[1]:
            return
        setattr(self.config_data, key, str(result[1]).upper())
        self.config_data.theme_name = "自定义"
        self._refresh_theme_buttons()
        self._refresh_color_buttons()
        self._changed()

    def _on_background_style_selected(self, _event: tk.Event | None = None) -> None:
        display = self.background_style_var.get()
        style = BACKGROUND_FROM_DISPLAY.get(display, "gradient")
        if style == "image" and not self.config_data.background_image:
            self._choose_background_image()
            return
        self._changed()

    def _choose_background_image(self) -> None:
        initial_dir = pictures_directory()
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="选择背景图片",
            initialdir=str(initial_dir),
            filetypes=[
                ("图片文件", "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff"),
                ("所有文件", "*.*"),
            ],
        )
        if not selected:
            if not self.config_data.background_image:
                self.config_data.background_style = "gradient"
                self._refresh_background_controls()
            return
        self.config_data.background_image = selected
        self.config_data.background_style = "image"
        # A photo is usually easiest to read with light text and a shadow.
        if hex_to_rgb(self.config_data.text_color)[0] + sum(hex_to_rgb(self.config_data.text_color)[1:]) < 360:
            self.config_data.text_color = "#F9FAFB"
        self.config_data.shadow = True
        self.shadow_var.set(True)
        self._refresh_color_buttons()
        self._refresh_background_controls()
        self._changed()

    def _remove_background_image(self) -> None:
        self.config_data.background_image = ""
        if self.config_data.background_style == "image":
            self.config_data.background_style = "gradient"
        self._refresh_background_controls()
        self._changed()

    def _on_ratio_selected(self, _event: tk.Event | None = None) -> None:
        selected = self.ratio_var.get()
        for name, width, height in self.presets:
            if name == selected:
                if width and height:
                    self._set_dimensions(width, height)
                    self._changed()
                else:
                    self.width_entry_focus()
                return

    def width_entry_focus(self) -> None:
        if hasattr(self, "width_entry"):
            self.width_entry.focus_set()
            self.width_entry.selection_range(0, "end")

    def _parse_dimension_entries(self) -> tuple[int, int]:
        try:
            width = int(self.width_var.get().strip())
            height = int(self.height_var.get().strip())
        except (TypeError, ValueError):
            raise ValueError("请在宽、高栏中输入整数像素值。") from None
        validate_export_size(width, height)
        return width, height

    def _apply_custom_dimensions(self) -> None:
        try:
            width, height = self._parse_dimension_entries()
        except ValueError as error:
            messagebox.showerror("尺寸无效", str(error), parent=self.root)
            return
        self._set_dimensions(width, height)
        self.ratio_var.set("自定义尺寸")
        self._changed()

    def _swap_dimensions(self) -> None:
        try:
            width, height = self._parse_dimension_entries()
        except ValueError as error:
            messagebox.showerror("尺寸无效", str(error), parent=self.root)
            return
        self._set_dimensions(height, width)
        self.ratio_var.set("自定义尺寸")
        self._changed()

    def _set_dimensions(self, width: int, height: int) -> None:
        self.config_data.output_width = width
        self.config_data.output_height = height
        self.width_var.set(str(width))
        self.height_var.set(str(height))
        self._update_size_info()
        self._select_preset_for_dimensions()

    # ------------------------------------------------------------- preview
    def _on_preview_configure(self, _event: tk.Event | None = None) -> None:
        self._schedule_preview(140)

    def _schedule_preview(self, delay: int = 90) -> None:
        if self._loading or not hasattr(self, "preview_canvas"):
            return
        if self._preview_after:
            try:
                self.root.after_cancel(self._preview_after)
            except tk.TclError:
                pass
        self._preview_after = self.root.after(delay, self._render_preview)

    def _render_preview(self) -> None:
        self._preview_after = None
        if self._loading:
            return
        self._sync_common_fields()
        canvas = self.preview_canvas
        canvas.update_idletasks()
        canvas_w = canvas.winfo_width()
        canvas_h = canvas.winfo_height()
        if canvas_w < 80 or canvas_h < 80:
            return

        margin = self.s(20)
        available_w = max(40, canvas_w - margin * 2)
        available_h = max(40, canvas_h - margin * 2)
        image_ratio = self.config_data.output_width / self.config_data.output_height
        scale = min(available_w / self.config_data.output_width, available_h / self.config_data.output_height)
        preview_w = max(32, round(self.config_data.output_width * scale))
        preview_h = max(32, round(self.config_data.output_height * scale))

        try:
            image = render_wallpaper(self.config_data, preview_w, preview_h)
            self._preview_photo = ImageTk.PhotoImage(image)
            canvas.delete("all")
            x = (canvas_w - preview_w) // 2
            y = (canvas_h - preview_h) // 2
            canvas.create_rectangle(
                x - 1,
                y - 1,
                x + preview_w,
                y + preview_h,
                outline="#2A3142",
                width=1,
            )
            canvas.create_image(x, y, anchor="nw", image=self._preview_photo)
        except Exception as error:  # Keep the UI alive if a font/image is bad.
            canvas.delete("all")
            canvas.create_text(
                canvas_w / 2,
                canvas_h / 2,
                text=f"预览暂时无法生成\n{error}",
                fill="#FCA5A5",
                width=max(100, canvas_w - 80),
                justify="center",
                font=("Microsoft YaHei UI", 10),
            )
            self.status_var.set("预览失败，请检查背景图片或字体")

    # --------------------------------------------------------------- persistence
    def _schedule_save(self) -> None:
        if self._loading:
            return
        if self._save_after:
            try:
                self.root.after_cancel(self._save_after)
            except tk.TclError:
                pass
        self.save_state_var.set("正在保存…")
        self._save_after = self.root.after(650, self._save_settings)

    def _save_settings(self) -> None:
        self._save_after = None
        path = settings_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(self.config_data.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporary, path)
            self.save_state_var.set("已自动保存")
        except OSError:
            self.save_state_var.set("设置无法保存")

    def _on_close(self) -> None:
        self._sync_common_fields()
        if hasattr(self, "width_var"):
            try:
                width, height = self._parse_dimension_entries()
                self.config_data.output_width = width
                self.config_data.output_height = height
            except ValueError:
                pass
        self._save_settings()
        self.root.destroy()

    # ----------------------------------------------------------------- output
    def _prepare_for_export(self) -> None:
        self._sync_common_fields()
        if hasattr(self, "width_var"):
            width, height = self._parse_dimension_entries()
            self.config_data.output_width = width
            self.config_data.output_height = height
        validate_export_size(self.config_data.output_width, self.config_data.output_height)
        if not self.config_data.text.strip():
            raise ValueError("先写下想放到壁纸上的一段话吧。")

    def _set_busy(self, busy: bool, status: str = "正在生成高清图片…") -> None:
        self.root.configure(cursor="watch" if busy else "")
        self.status_var.set(status)
        self.export_button.state(["disabled"] if busy else ["!disabled"])
        self.apply_button.state(["disabled"] if busy else ["!disabled"])
        self.root.update_idletasks()

    def _export_image(self) -> None:
        try:
            self._prepare_for_export()
        except ValueError as error:
            messagebox.showwarning("还不能导出", str(error), parent=self.root)
            return

        width = self.config_data.output_width
        height = self.config_data.output_height
        target_dir = pictures_directory() / "座右铭壁纸"
        initialdir = target_dir if target_dir.is_dir() else pictures_directory()
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="导出壁纸图片",
            initialdir=str(initialdir),
            initialfile=f"座右铭_{width}x{height}.png",
            defaultextension=".png",
            filetypes=[("PNG 图片", "*.png"), ("JPEG 图片", "*.jpg *.jpeg")],
        )
        if not selected:
            return

        self._set_busy(True)
        try:
            path = save_wallpaper(self.config_data, selected)
            self.status_var.set(f"已导出：{path.name}")
            self._set_busy(False, "图片已导出")
            if messagebox.askyesno(
                "导出完成",
                f"壁纸已保存到：\n{path}\n\n是否打开所在文件夹？",
                parent=self.root,
            ):
                self._open_folder(path.parent)
        except (OSError, ValueError) as error:
            self._set_busy(False, "导出失败")
            messagebox.showerror("导出失败", str(error), parent=self.root)
        finally:
            self._set_busy(False, self.status_var.get())

    def _set_wallpaper(self) -> None:
        if os.name != "nt":
            messagebox.showinfo(
                "当前系统不支持一键设置",
                "请先导出图片，再在系统设置中将它设为壁纸。",
                parent=self.root,
            )
            return
        try:
            self._prepare_for_export()
        except ValueError as error:
            messagebox.showwarning("还不能设置", str(error), parent=self.root)
            return

        target_dir = pictures_directory() / "座右铭壁纸"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = target_dir / f"座右铭_{timestamp}.png"
        self._set_busy(True, "正在生成并应用壁纸…")
        try:
            path = save_wallpaper(self.config_data, destination)
            set_windows_wallpaper(path, self.config_data.wallpaper_fit)
            self._last_wallpaper_path = path
            self.status_var.set("Windows 壁纸已更新")
            self._set_busy(False, "壁纸已更新")
            messagebox.showinfo(
                "壁纸已设置",
                f"这段话已经出现在桌面上。\n\n壁纸文件：\n{path}",
                parent=self.root,
            )
        except (OSError, ValueError) as error:
            self._set_busy(False, "设置失败")
            messagebox.showerror(
                "设置壁纸失败",
                f"{error}\n\n你也可以先导出图片，再通过 Windows“个性化”设置手动应用。",
                parent=self.root,
            )
        finally:
            self._set_busy(False, self.status_var.get())

    @staticmethod
    def _open_folder(folder: Path) -> None:
        try:
            if os.name == "nt":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system(f'open "{folder}"')
            else:
                os.system(f'xdg-open "{folder}"')
        except OSError:
            pass


def main() -> None:
    enable_dpi_awareness()
    root = tk.Tk()
    app = WallpaperStudio(root)
    if "--smoke-test" in sys.argv:
        root.after(1800, app._on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
