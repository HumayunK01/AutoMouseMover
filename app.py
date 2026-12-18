"""
app.py
Apple-Inspired, Minimalist & Intuitive GUI for Windows Input Device Host (WinInputHost).
Features macOS System Settings / Control Center aesthetics, segmented navigation,
squircle icon badges, DWM native titlebar sync, Win32 SendInput kinematics,
OS idle-awareness, anti-screen-capture (WDA_EXCLUDEFROMCAPTURE), and disguise mode.
"""

import ctypes
from ctypes import wintypes
import os
import random
import sys
import threading
import time
import tkinter.font as tkfont
from typing import Callable, Optional, Tuple

# Auto-resolve .venv site-packages if running from global Python
_venv_site_pkgs = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Lib", "site-packages")
if os.path.isdir(_venv_site_pkgs) and _venv_site_pkgs not in sys.path:
    sys.path.insert(0, _venv_site_pkgs)

import customtkinter as ctk
from PIL import Image, ImageDraw
import pystray

from mover_engine import MoverEngine, get_system_idle_seconds, set_keep_awake

APP_VERSION = "v2.1"

DISGUISE_IDENTITIES = [
    "Input Device Host",
    "Display Calibration Host",
    "HID Touchpad Service",
    "Desktop Audio Monitor",
    "System Power Host",
]

# Win32 Constants for Global Hotkeys, Anti-Capture & DWM Chrome
WM_HOTKEY = 0x0312
VK_F6 = 0x75
VK_F8 = 0x77
HOTKEY_TOGGLE_ID = 1001
HOTKEY_PANIC_ID = 1002

WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_CAPTION_COLOR = 35
DWMWCP_ROUND = 2


def get_resource_path(relative_path: str) -> str:
    """Get absolute path to resource, works for dev and for PyInstaller bundle."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("microsoft.windows.inputhost.v1")
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass


def _get_toplevel_hwnd(window) -> int:
    user32 = ctypes.windll.user32
    inner_hwnd = window.winfo_id()
    return user32.GetParent(inner_hwnd) or inner_hwnd


def set_window_capture_excluded(window, excluded: bool) -> bool:
    """
    Sets Windows Display Affinity (WDA_EXCLUDEFROMCAPTURE) on a Tk/CTk window
    so it is invisible to screenshots, screen sharing, and capture tools.
    """
    try:
        hwnd = _get_toplevel_hwnd(window)
        affinity = WDA_EXCLUDEFROMCAPTURE if excluded else WDA_NONE
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, affinity))
    except Exception:
        return False


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def apply_apple_window_chrome(window, is_dark: bool, caption_hex: Optional[str] = None):
    """
    Syncs Windows 11 DWM native titlebar theme, caption color, and rounded corners
    so the native frame blends seamlessly into the Apple-style canvas.
    """
    try:
        hwnd = _get_toplevel_hwnd(window)
        dwmapi = ctypes.windll.dwmapi

        dark_val = ctypes.c_int(1 if is_dark else 0)
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark_val), ctypes.sizeof(dark_val)
        )

        corner_val = ctypes.c_int(DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner_val), ctypes.sizeof(corner_val)
        )

        bg_hex = caption_hex or ("#161618" if is_dark else "#F5F5F7")
        r, g, b = _hex_to_rgb(bg_hex)
        colorref = ctypes.c_uint32((b << 16) | (g << 8) | r)
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(colorref), ctypes.sizeof(colorref)
        )
    except Exception:
        pass


def load_bundled_fonts():
    """Dynamically loads bundled TTF fonts as fallback into Windows process memory."""
    try:
        fonts_dir = get_resource_path(os.path.join("assets", "fonts"))
        if os.path.isdir(fonts_dir):
            FR_PRIVATE = 0x10
            for fname in os.listdir(fonts_dir):
                if fname.lower().endswith((".ttf", ".otf")):
                    fpath = os.path.abspath(os.path.join(fonts_dir, fname))
                    ctypes.windll.gdi32.AddFontResourceExW(fpath, FR_PRIVATE, 0)
    except Exception:
        pass


load_bundled_fonts()

ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")


# ------------------------------------------------------------------
# High-DPI Supersampled Apple Visual Generators (PIL)
# ------------------------------------------------------------------
def load_app_icon(name: str, color_light: str = "dark", color_dark: str = "light", size: tuple = (16, 16)) -> Optional[ctk.CTkImage]:
    """Loads a Lucide icon with light and dark mode variants."""
    try:
        path_l = get_resource_path(os.path.join("assets", "icons", f"{name}_{color_light}.png"))
        path_d = get_resource_path(os.path.join("assets", "icons", f"{name}_{color_dark}.png"))
        if os.path.exists(path_l) and os.path.exists(path_d):
            return ctk.CTkImage(light_image=Image.open(path_l), dark_image=Image.open(path_d), size=size)
        elif os.path.exists(path_l):
            img_l = Image.open(path_l)
            return ctk.CTkImage(light_image=img_l, dark_image=img_l, size=size)
    except Exception:
        pass
    return None


def load_tinted_icon(name: str, color: str = "white", size: tuple = (16, 16)) -> Optional[ctk.CTkImage]:
    """Loads a single-color Lucide icon."""
    try:
        path = get_resource_path(os.path.join("assets", "icons", f"{name}_{color}.png"))
        if os.path.exists(path):
            img = Image.open(path)
            return ctk.CTkImage(light_image=img, dark_image=img, size=size)
    except Exception:
        pass
    return None


def _render_squircle_pil(icon_name: str, bg_hex: str, badge_size: int, glyph_size: int) -> Image.Image:
    scale = 4
    big = badge_size * scale
    radius = int(big * 0.26)
    r, g, b = _hex_to_rgb(bg_hex)

    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle([(0, 0), (big - 1, big - 1)], radius=radius, fill=(r, g, b, 255))

    # Downsample to 2x logical size for crisp Retina/HiDPI display
    out_dim = badge_size * 2
    badge = canvas.resize((out_dim, out_dim), Image.Resampling.LANCZOS)

    glyph_path = get_resource_path(os.path.join("assets", "icons", f"{icon_name}_white.png"))
    if os.path.exists(glyph_path):
        try:
            g_dim = glyph_size * 2
            glyph = Image.open(glyph_path).convert("RGBA").resize((g_dim, g_dim), Image.Resampling.LANCZOS)
            offset = (out_dim - g_dim) // 2
            badge.alpha_composite(glyph, (offset, offset))
        except Exception:
            pass
    return badge


def create_squircle_badge(
    icon_name: str,
    bg_light: str,
    bg_dark: Optional[str] = None,
    badge_size: int = 28,
    glyph_size: int = 15,
) -> ctk.CTkImage:
    """Creates a macOS/iOS System Settings rounded squircle icon badge."""
    img_l = _render_squircle_pil(icon_name, bg_light, badge_size, glyph_size)
    img_d = _render_squircle_pil(icon_name, bg_dark or bg_light, badge_size, glyph_size)
    return ctk.CTkImage(light_image=img_l, dark_image=img_d, size=(badge_size, badge_size))


def create_status_orb(core_hex: str, halo_alpha: int = 46, size: int = 16) -> ctk.CTkImage:
    """Creates a glowing Apple Control Center status indicator dot."""
    big = 64
    r, g, b = _hex_to_rgb(core_hex)
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    if halo_alpha > 0:
        draw.ellipse([(4, 4), (60, 60)], fill=(r, g, b, halo_alpha))
    draw.ellipse([(17, 17), (47, 47)], fill=(r, g, b, 255))
    out = canvas.resize((size * 2, size * 2), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=out, dark_image=out, size=(size, size))


def create_selection_check(active: bool) -> ctk.CTkImage:
    """Creates an Apple circular checkmark radio badge (18x18)."""
    big = 72
    if active:
        def _make(hex_col: str) -> Image.Image:
            r, g, b = _hex_to_rgb(hex_col)
            c = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            d = ImageDraw.Draw(c)
            d.ellipse([(4, 4), (68, 68)], fill=(r, g, b, 255))
            # Crisp checkmark stroke
            d.line([(21, 37), (31, 47), (51, 25)], fill=(255, 255, 255, 255), width=6, joint="curve")
            return c.resize((36, 36), Image.Resampling.LANCZOS)

        return ctk.CTkImage(light_image=_make("#007AFF"), dark_image=_make("#0A84FF"), size=(18, 18))
    else:
        def _make_ring(hex_col: str) -> Image.Image:
            r, g, b = _hex_to_rgb(hex_col)
            c = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            d = ImageDraw.Draw(c)
            d.ellipse([(6, 6), (66, 66)], outline=(r, g, b, 220), width=4)
            return c.resize((36, 36), Image.Resampling.LANCZOS)

        return ctk.CTkImage(light_image=_make_ring("#C7C7CC"), dark_image=_make_ring("#48484A"), size=(18, 18))


def create_tray_image(status: str = "idle", anonymous: bool = True) -> Image.Image:
    """Generates a 64x64 tray icon. Uses a minimal neutral system ring in anonymous mode."""
    if anonymous:
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        outer = (142, 142, 147, 230)
        inner = (52, 199, 89, 255) if status == "running" else (142, 142, 147, 220)
        draw.ellipse([(10, 10), (54, 54)], outline=outer, width=5)
        draw.ellipse([(22, 22), (42, 42)], fill=inner)
        return img

    mouse_png_path = get_resource_path(os.path.join("assets", "mouse.png"))
    if os.path.exists(mouse_png_path):
        try:
            base = Image.open(mouse_png_path).convert("RGBA")
            bbox = base.getbbox()
            if bbox:
                base = base.crop(bbox)
            w, h = base.size
            max_dim = max(w, h)
            square = Image.new("RGBA", (max_dim, max_dim), (0, 0, 0, 0))
            square.paste(base, ((max_dim - w) // 2, (max_dim - h) // 2), mask=base)
            tray = square.resize((64, 64), Image.Resampling.LANCZOS)

            draw = ImageDraw.Draw(tray)
            color = (52, 199, 89, 255) if status == "running" else (0, 122, 255, 255)
            draw.ellipse([(42, 42), (62, 62)], fill=(22, 22, 24, 255))
            draw.ellipse([(45, 45), (59, 59)], fill=color)
            return tray
        except Exception:
            pass

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fill_color = (52, 199, 89, 255) if status == "running" else (0, 122, 255, 255)
    draw.rounded_rectangle([(14, 8), (50, 56)], radius=10, fill=fill_color)
    draw.rectangle([(30, 14), (34, 26)], fill=(255, 255, 255, 240))
    return img


class GlobalHotkeyThread(threading.Thread):
    """
    Background Windows message loop listening for global F6 (toggle) and F8 (panic hide).
    """

    def __init__(self, on_toggle, on_panic):
        super().__init__(daemon=True)
        self.on_toggle = on_toggle
        self.on_panic = on_panic
        self._stop_event = threading.Event()

    def run(self):
        user32 = ctypes.windll.user32
        reg_toggle = user32.RegisterHotKey(None, HOTKEY_TOGGLE_ID, 0, VK_F6)
        reg_panic = user32.RegisterHotKey(None, HOTKEY_PANIC_ID, 0, VK_F8)
        if not reg_toggle and not reg_panic:
            return

        msg = wintypes.MSG()
        while not self._stop_event.is_set():
            has_msg = user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)
            if has_msg:
                if msg.message == WM_HOTKEY:
                    if msg.wParam == HOTKEY_TOGGLE_ID:
                        self.on_toggle()
                    elif msg.wParam == HOTKEY_PANIC_ID:
                        self.on_panic()
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            else:
                time.sleep(0.04)

        if reg_toggle:
            user32.UnregisterHotKey(None, HOTKEY_TOGGLE_ID)
        if reg_panic:
            user32.UnregisterHotKey(None, HOTKEY_PANIC_ID)

    def stop(self):
        self._stop_event.set()


class ModernMouseMoverApp(ctk.CTk):
    WIN_W = 475
    WIN_H = 620

    def __init__(self, start_minimized: bool = False):
        super().__init__()

        self.disguise_name = random.choice(DISGUISE_IDENTITIES)
        self.disguise_enabled = True
        self.anti_capture_enabled = True

        self.title(self.disguise_name)
        self.geometry(f"{self.WIN_W}x{self.WIN_H}")
        self.resizable(False, False)

        # Apple HIG Light / Dark Palette
        self.CLR_CANVAS = ("#F5F5F7", "#161618")
        self.CLR_CARD = ("#FFFFFF", "#212124")
        self.CLR_CARD_HOVER = ("#FAFAFC", "#28282C")
        self.CLR_CARD_ACTIVE_BG = ("#F0F7FF", "#162336")
        self.CLR_BORDER = ("#E5E5EA", "#323236")
        self.CLR_DIVIDER = ("#EFEFF4", "#2C2C30")

        self.CLR_SEG_TRACK = ("#E5E5EA", "#2A2A2E")
        self.CLR_SEG_THUMB = ("#FFFFFF", "#3A3A40")
        self.CLR_PILL_BG = ("#EFEFF4", "#2C2C30")
        self.CLR_PILL_HOVER = ("#E2E2E8", "#38383E")

        self.CLR_BLUE = ("#007AFF", "#0A84FF")
        self.CLR_BLUE_HOVER = ("#0062CC", "#0070E0")
        self.CLR_GREEN = ("#34C759", "#30D158")
        self.CLR_AMBER = ("#FF9500", "#FF9F0A")
        self.CLR_RED = ("#FF3B30", "#FF453A")
        self.CLR_RED_HOVER = ("#D70015", "#E0352B")

        self.CLR_INK = ("#1D1D1F", "#F5F5F7")
        self.CLR_SECONDARY = ("#6E6E73", "#A1A1A6")
        self.CLR_TERTIARY = ("#86868B", "#6E6E73")

        self.configure(fg_color=self.CLR_CANVAS)

        # Set Window & Taskbar Icon
        ico_file = get_resource_path("app_icon.ico")
        if not os.path.exists(ico_file):
            ico_file = get_resource_path(os.path.join("assets", "mouse.ico"))
        if os.path.exists(ico_file):
            try:
                self.iconbitmap(ico_file)
            except Exception:
                pass

        # State Variables
        self.current_theme = "Light"
        self.active_tab = "control"  # 'control' or 'settings'
        self.start_time: Optional[float] = None
        self.selected_mode = "phantom"
        self.current_status = "stopped"
        self._last_telemetry_str = ""
        self.mode_cards = {}
        self.chip_buttons = {}
        self.tray_icon: Optional[pystray.Icon] = None

        # Resolve sharpest SF-Pro-like font available on Windows 11 / 10
        available_fonts = set(tkfont.families())
        disp_family = (
            "Segoe UI Variable Display"
            if "Segoe UI Variable Display" in available_fonts
            else ("Segoe UI" if "Segoe UI" in available_fonts else "Poppins")
        )
        text_family = (
            "Segoe UI Variable Text"
            if "Segoe UI Variable Text" in available_fonts
            else ("Segoe UI" if "Segoe UI" in available_fonts else "Poppins")
        )

        self.font_nav_title = ctk.CTkFont(family=disp_family, size=15, weight="bold")
        self.font_hero_title = ctk.CTkFont(family=disp_family, size=17, weight="bold")
        self.font_section = ctk.CTkFont(family=text_family, size=12, weight="bold")
        self.font_card_title = ctk.CTkFont(family=text_family, size=13, weight="bold")
        self.font_body = ctk.CTkFont(family=text_family, size=12)
        self.font_body_medium = ctk.CTkFont(family=text_family, size=12, weight="bold")
        self.font_sub = ctk.CTkFont(family=text_family, size=11)
        self.font_caption = ctk.CTkFont(family=text_family, size=10)
        self.font_caption_bold = ctk.CTkFont(family=text_family, size=10, weight="bold")
        self.font_cta = ctk.CTkFont(family=disp_family, size=14, weight="bold")

        # Pre-render High-DPI Squircle Badges & Indicators
        self.icon_tray = load_app_icon("inbox", "dark", "light", (14, 14))
        self.icon_moon = load_app_icon("moon", "dark", "light", (14, 14))
        self.icon_sun = load_app_icon("sun", "dark", "light", (14, 14))
        self.icon_refresh = load_app_icon("refresh-cw", "dark", "light", (13, 13))
        self.icon_play = load_tinted_icon("play", "white", (15, 15))
        self.icon_stop = load_tinted_icon("square", "white", (13, 13))

        self.badge_brand = create_squircle_badge("compass", "#1D1D1F", "#3A3A40", badge_size=26, glyph_size=15)
        self.badge_interval = create_squircle_badge("timer", "#FF9500", "#FF9F0A", badge_size=24, glyph_size=14)

        self.mode_badges = {
            "phantom": create_squircle_badge("ghost", "#5856D6", "#5E5CE6", badge_size=28, glyph_size=15),
            "stealth": create_squircle_badge("shield", "#34C759", "#30D158", badge_size=28, glyph_size=15),
            "human": create_squircle_badge("wind", "#007AFF", "#0A84FF", badge_size=28, glyph_size=15),
            "circle": create_squircle_badge("orbit", "#30B0C7", "#40C8E0", badge_size=28, glyph_size=15),
        }

        self.settings_badges = {
            "awake": create_squircle_badge("sun", "#FF9500", "#FF9F0A", badge_size=30, glyph_size=16),
            "handoff": create_squircle_badge("mouse-pointer-2", "#007AFF", "#0A84FF", badge_size=30, glyph_size=16),
            "capture": create_squircle_badge("shield", "#5856D6", "#5E5CE6", badge_size=30, glyph_size=16),
            "disguise": create_squircle_badge("ghost", "#30B0C7", "#40C8E0", badge_size=30, glyph_size=16),
        }

        self.check_on = create_selection_check(True)
        self.check_off = create_selection_check(False)

        self.orb_idle = create_status_orb("#8E8E93", halo_alpha=28, size=18)
        self.orb_active = create_status_orb("#34C759", halo_alpha=54, size=18)
        self.orb_standby = create_status_orb("#007AFF", halo_alpha=46, size=18)
        self.orb_paused = create_status_orb("#FF9500", halo_alpha=50, size=18)

        # Initialize Mover Engine
        self.engine = MoverEngine(
            on_move=self._on_engine_move,
            on_status_change=self._on_engine_status_change,
        )
        self.engine.mode = self.selected_mode

        # Build Apple-Style Layout
        self._build_top_bar()
        self._build_segmented_nav()

        # Content Container (holds Control View & Settings View)
        self.content_area = ctk.CTkFrame(self, fg_color="transparent")
        self.content_area.pack(fill="both", expand=True, padx=20, pady=(0, 6))

        self.control_view = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.settings_view = ctk.CTkFrame(self.content_area, fg_color="transparent")

        self._build_control_view()
        self._build_settings_view()

        # Persistent Bottom Primary Action Dock
        self._build_bottom_dock()

        # Activate default view
        self.switch_tab("control")

        # Keyboard shortcuts
        self.bind("<F6>", lambda e: self.toggle_mover())
        self.bind("<F8>", lambda e: self.hide_to_background())
        self.bind("<space>", lambda e: self.toggle_mover())
        self.bind("<Escape>", lambda e: self.hide_to_background())

        # Global Hotkey Thread
        self.hotkey_thread = GlobalHotkeyThread(
            on_toggle=self._on_global_hotkey,
            on_panic=self._on_panic_hotkey,
        )
        self.hotkey_thread.start()

        # Initialize System Tray in background thread
        self._init_tray_icon()

        # Close button behavior
        self.protocol("WM_DELETE_WINDOW", self._on_window_close_clicked)

        # Position & apply native DWM + Anti-Capture attributes
        self.center_on_screen()
        self.after(50, self._sync_native_window_effects)
        self.after(200, self._tick_telemetry)
        if start_minimized:
            self.after(90, self.hide_to_background)

    def _sync_native_window_effects(self):
        apply_apple_window_chrome(self, is_dark=(self.current_theme == "Dark"))
        set_window_capture_excluded(self, self.anti_capture_enabled)

    def center_on_screen(self):
        """Positions the window dead-center in the primary display's usable work area."""
        self.update_idletasks()
        scaling = ctk.ScalingTracker.get_window_scaling(self)
        phys_w = round(self.WIN_W * scaling)
        phys_h = round(self.WIN_H * scaling)

        pos_x, pos_y = None, None
        try:
            user32 = ctypes.windll.user32
            rect = wintypes.RECT()
            if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                work_w = rect.right - rect.left
                work_h = rect.bottom - rect.top
                pos_x = rect.left + max(0, (work_w - phys_w) // 2)
                pos_y = rect.top + max(0, (work_h - phys_h) // 2)
        except Exception:
            pass

        if pos_x is None or pos_y is None:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            pos_x = max(0, (sw - phys_w) // 2)
            pos_y = max(0, (sh - phys_h) // 2)

        self.geometry(f"{self.WIN_W}x{self.WIN_H}+{pos_x}+{pos_y}")

    # ------------------------------------------------------------------
    # Top Bar & Apple Segmented Navigation
    # ------------------------------------------------------------------
    def _build_top_bar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=20, pady=(14, 10))

        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left")

        ctk.CTkLabel(left, image=self.badge_brand, text="", width=26, height=26).pack(side="left", padx=(0, 8))

        self.app_title_lbl = ctk.CTkLabel(
            left,
            text=self.disguise_name,
            font=self.font_nav_title,
            text_color=self.CLR_INK,
        )
        self.app_title_lbl.pack(side="left")

        self.privacy_pill = ctk.CTkButton(
            left,
            text="Protected",
            font=self.font_caption_bold,
            height=20,
            width=66,
            corner_radius=10,
            fg_color=("#E4F8EB", "#0F3820"),
            hover_color=("#D0F2DC", "#154A2B"),
            text_color=("#1D8348", "#30D158"),
            command=lambda: self.switch_tab("settings"),
        )
        self.privacy_pill.pack(side="left", padx=(8, 0))

        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right")

        self.tray_btn = ctk.CTkButton(
            right,
            text=" Tray",
            image=self.icon_tray,
            compound="left",
            width=66,
            height=28,
            corner_radius=8,
            font=self.font_sub,
            fg_color=self.CLR_PILL_BG,
            hover_color=self.CLR_PILL_HOVER,
            text_color=self.CLR_INK,
            command=self.hide_to_background,
        )
        self.tray_btn.pack(side="left", padx=(0, 6))

        self.theme_btn = ctk.CTkButton(
            right,
            text="",
            image=self.icon_moon,
            width=32,
            height=28,
            corner_radius=8,
            fg_color=self.CLR_PILL_BG,
            hover_color=self.CLR_PILL_HOVER,
            command=self.toggle_theme,
        )
        self.theme_btn.pack(side="left")

    def _build_segmented_nav(self):
        track = ctk.CTkFrame(
            self,
            fg_color=self.CLR_SEG_TRACK,
            corner_radius=10,
            height=34,
        )
        track.pack(fill="x", padx=20, pady=(0, 12))
        track.columnconfigure(0, weight=1)
        track.columnconfigure(1, weight=1)

        self.seg_control_btn = ctk.CTkButton(
            track,
            text="Control",
            font=self.font_body_medium,
            height=28,
            corner_radius=8,
            command=lambda: self.switch_tab("control"),
        )
        self.seg_control_btn.grid(row=0, column=0, sticky="ew", padx=(3, 2), pady=3)

        self.seg_settings_btn = ctk.CTkButton(
            track,
            text="Privacy & Settings",
            font=self.font_body_medium,
            height=28,
            corner_radius=8,
            command=lambda: self.switch_tab("settings"),
        )
        self.seg_settings_btn.grid(row=0, column=1, sticky="ew", padx=(2, 3), pady=3)

    def switch_tab(self, tab_name: str):
        self.active_tab = tab_name
        if tab_name == "control":
            self.settings_view.pack_forget()
            self.control_view.pack(fill="both", expand=True)
            self.seg_control_btn.configure(
                fg_color=self.CLR_SEG_THUMB,
                hover_color=self.CLR_SEG_THUMB,
                text_color=self.CLR_INK,
            )
            self.seg_settings_btn.configure(
                fg_color="transparent",
                hover_color=self.CLR_PILL_HOVER,
                text_color=self.CLR_SECONDARY,
            )
        else:
            self.control_view.pack_forget()
            self.settings_view.pack(fill="both", expand=True)
            self.seg_settings_btn.configure(
                fg_color=self.CLR_SEG_THUMB,
                hover_color=self.CLR_SEG_THUMB,
                text_color=self.CLR_INK,
            )
            self.seg_control_btn.configure(
                fg_color="transparent",
                hover_color=self.CLR_PILL_HOVER,
                text_color=self.CLR_SECONDARY,
            )

    # ------------------------------------------------------------------
    # View 1: Control Tab (Status Hero + 2x2 Mode Cards + Interval Card)
    # ------------------------------------------------------------------
    def _build_control_view(self):
        # 1. Control Center Live Status Card
        self.hero_card = ctk.CTkFrame(
            self.control_view,
            corner_radius=14,
            fg_color=self.CLR_CARD,
            border_width=1,
            border_color=self.CLR_BORDER,
        )
        self.hero_card.pack(fill="x", pady=(0, 12))

        hero_in = ctk.CTkFrame(self.hero_card, fg_color="transparent")
        hero_in.pack(fill="x", padx=16, pady=(14, 13))

        top_row = ctk.CTkFrame(hero_in, fg_color="transparent")
        top_row.pack(fill="x")

        self.hero_orb_lbl = ctk.CTkLabel(top_row, image=self.orb_idle, text="", width=18, height=18)
        self.hero_orb_lbl.pack(side="left", padx=(0, 8))

        self.hero_title = ctk.CTkLabel(
            top_row,
            text="Ready",
            font=self.font_hero_title,
            text_color=self.CLR_INK,
            height=22,
            anchor="w",
        )
        self.hero_title.pack(side="left")

        self.telemetry_lbl = ctk.CTkLabel(
            top_row,
            text="Idle 0s  •  0 nudges",
            font=self.font_sub,
            text_color=self.CLR_SECONDARY,
            height=20,
        )
        self.telemetry_lbl.pack(side="right")

        self.hero_desc = ctk.CTkLabel(
            hero_in,
            text="Press Start or F6 anytime to prevent sleep and away status.",
            font=self.font_body,
            text_color=self.CLR_SECONDARY,
            height=19,
            anchor="w",
        )
        self.hero_desc.pack(fill="x", pady=(4, 10))

        self.countdown_bar = ctk.CTkProgressBar(
            hero_in,
            height=5,
            corner_radius=3,
            fg_color=self.CLR_DIVIDER,
            progress_color=self.CLR_BLUE,
        )
        self.countdown_bar.pack(fill="x")
        self.countdown_bar.set(0.0)

        # 2. Movement Style (2x2 Apple Selection Cards)
        style_hdr = ctk.CTkFrame(self.control_view, fg_color="transparent")
        style_hdr.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(
            style_hdr,
            text="Movement Style",
            font=self.font_section,
            text_color=self.CLR_SECONDARY,
            height=18,
        ).pack(side="left", padx=2)

        grid = ctk.CTkFrame(self.control_view, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 12))
        grid.columnconfigure(0, weight=1, uniform="mode")
        grid.columnconfigure(1, weight=1, uniform="mode")

        mode_specs = [
            ("phantom", "Smart Idle", "Only nudges when idle", 0, 0),
            ("stealth", "Subtle Nudge", "1–3 px shift in place", 0, 1),
            ("human", "Natural Glide", "Smooth human curves", 1, 0),
            ("circle", "Gentle Orbit", "Soft circular drift", 1, 1),
        ]

        for m_key, m_title, m_sub, r, c in mode_specs:
            card = ctk.CTkFrame(
                grid,
                corner_radius=12,
                fg_color=self.CLR_CARD,
                border_width=1,
                border_color=self.CLR_BORDER,
            )
            padx = (0, 5) if c == 0 else (5, 0)
            pady = (0, 5) if r == 0 else (5, 0)
            card.grid(row=r, column=c, sticky="nsew", padx=padx, pady=pady)

            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="both", expand=True, padx=12, pady=10)

            icon_row = ctk.CTkFrame(inner, fg_color="transparent")
            icon_row.pack(fill="x", pady=(0, 6))

            ctk.CTkLabel(
                icon_row,
                image=self.mode_badges[m_key],
                text="",
                width=28,
                height=28,
            ).pack(side="left")

            chk_lbl = ctk.CTkLabel(
                icon_row,
                image=self.check_off,
                text="",
                width=18,
                height=18,
            )
            chk_lbl.pack(side="right")

            t_lbl = ctk.CTkLabel(
                inner,
                text=m_title,
                font=self.font_card_title,
                text_color=self.CLR_INK,
                height=20,
                anchor="w",
            )
            t_lbl.pack(fill="x")

            s_lbl = ctk.CTkLabel(
                inner,
                text=m_sub,
                font=self.font_sub,
                text_color=self.CLR_SECONDARY,
                height=17,
                anchor="w",
            )
            s_lbl.pack(fill="x", pady=(1, 0))

            self.mode_cards[m_key] = {"card": card, "check": chk_lbl, "title": t_lbl}
            self._make_card_interactive(card, m_key)

        self._refresh_mode_cards()

        # 3. Timing / Check Interval Card
        freq_card = ctk.CTkFrame(
            self.control_view,
            corner_radius=14,
            fg_color=self.CLR_CARD,
            border_width=1,
            border_color=self.CLR_BORDER,
        )
        freq_card.pack(fill="x")

        f_in = ctk.CTkFrame(freq_card, fg_color="transparent")
        f_in.pack(fill="x", padx=16, pady=(12, 13))

        f_top = ctk.CTkFrame(f_in, fg_color="transparent")
        f_top.pack(fill="x")

        ctk.CTkLabel(f_top, image=self.badge_interval, text="", width=24, height=24).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            f_top,
            text="Interval",
            font=self.font_card_title,
            text_color=self.CLR_INK,
        ).pack(side="left")

        self.freq_val_lbl = ctk.CTkLabel(
            f_top,
            text="Every ~5 sec",
            font=self.font_body_medium,
            text_color=self.CLR_BLUE,
        )
        self.freq_val_lbl.pack(side="right")

        self.slider = ctk.CTkSlider(
            f_in,
            from_=1,
            to=60,
            number_of_steps=59,
            height=16,
            corner_radius=8,
            button_corner_radius=8,
            fg_color=self.CLR_DIVIDER,
            progress_color=self.CLR_BLUE,
            button_color=self.CLR_BLUE,
            button_hover_color=self.CLR_BLUE_HOVER,
            command=self._on_slider_change,
        )
        self.slider.pack(fill="x", pady=(10, 10))
        self.slider.set(5)

        chips = ctk.CTkFrame(f_in, fg_color="transparent")
        chips.pack(fill="x")
        for sec in [3, 5, 10, 15, 30, 60]:
            chip = ctk.CTkButton(
                chips,
                text=f"{sec}s",
                font=self.font_sub,
                height=26,
                width=0,
                corner_radius=13,
                command=lambda s=sec: self.set_interval(s),
            )
            chip.pack(side="left", fill="x", expand=True, padx=2)
            self.chip_buttons[sec] = chip

        self._refresh_chip_buttons()

    def _make_card_interactive(self, card: ctk.CTkFrame, mode_key: str):
        """Binds click & flicker-free hover across the entire mode card and all child widgets."""

        def on_click(_event=None):
            self.select_mode(mode_key)

        def on_enter(_event=None):
            if self.selected_mode != mode_key:
                card.configure(fg_color=self.CLR_CARD_HOVER)

        def on_leave(event):
            if self.selected_mode == mode_key:
                return
            try:
                hovered = self.winfo_containing(event.x_root, event.y_root)
                w = hovered
                while w is not None:
                    if w == card:
                        return
                    w = getattr(w, "master", None)
            except Exception:
                pass
            card.configure(fg_color=self.CLR_CARD)

        def bind_tree(widget):
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass
            widget.bind("<Button-1>", on_click, add="+")
            widget.bind("<Enter>", on_enter, add="+")
            widget.bind("<Leave>", on_leave, add="+")
            for child in widget.winfo_children():
                bind_tree(child)

        bind_tree(card)

    def _refresh_mode_cards(self):
        for m_key, parts in self.mode_cards.items():
            card = parts["card"]
            chk = parts["check"]
            if m_key == self.selected_mode:
                card.configure(
                    fg_color=self.CLR_CARD_ACTIVE_BG,
                    border_width=2,
                    border_color=self.CLR_BLUE,
                )
                chk.configure(image=self.check_on)
            else:
                card.configure(
                    fg_color=self.CLR_CARD,
                    border_width=1,
                    border_color=self.CLR_BORDER,
                )
                chk.configure(image=self.check_off)

    def _refresh_chip_buttons(self):
        curr_val = int(self.slider.get())
        for sec, chip in self.chip_buttons.items():
            if sec == curr_val:
                chip.configure(
                    fg_color=self.CLR_BLUE,
                    hover_color=self.CLR_BLUE_HOVER,
                    text_color="#FFFFFF",
                )
            else:
                chip.configure(
                    fg_color=self.CLR_PILL_BG,
                    hover_color=self.CLR_PILL_HOVER,
                    text_color=self.CLR_INK,
                )

    # ------------------------------------------------------------------
    # View 2: Privacy & Settings Tab (macOS System Settings Grouped Lists)
    # ------------------------------------------------------------------
    def _build_settings_view(self):
        # Group 1: Power & Handoff
        ctk.CTkLabel(
            self.settings_view,
            text="Power & Handoff",
            font=self.font_section,
            text_color=self.CLR_SECONDARY,
            height=18,
            anchor="w",
        ).pack(fill="x", padx=2, pady=(0, 6))

        grp_power = ctk.CTkFrame(
            self.settings_view,
            corner_radius=14,
            fg_color=self.CLR_CARD,
            border_width=1,
            border_color=self.CLR_BORDER,
        )
        grp_power.pack(fill="x", pady=(0, 14))

        self.awake_switch = self._add_settings_row(
            parent=grp_power,
            badge=self.settings_badges["awake"],
            title="Keep Screen Awake",
            subtitle="Prevents Windows sleep, screen lock, and screensaver",
            command=self._on_toggle_awake,
            default_on=True,
            show_divider=True,
        )

        self.autopause_switch = self._add_settings_row(
            parent=grp_power,
            badge=self.settings_badges["handoff"],
            title="Smart Handoff",
            subtitle="Pauses immediately whenever you touch the mouse",
            command=self._on_toggle_autopause,
            default_on=True,
            show_divider=False,
        )

        # Group 2: Stealth & Privacy
        ctk.CTkLabel(
            self.settings_view,
            text="Stealth & Privacy",
            font=self.font_section,
            text_color=self.CLR_SECONDARY,
            height=18,
            anchor="w",
        ).pack(fill="x", padx=2, pady=(0, 6))

        grp_privacy = ctk.CTkFrame(
            self.settings_view,
            corner_radius=14,
            fg_color=self.CLR_CARD,
            border_width=1,
            border_color=self.CLR_BORDER,
        )
        grp_privacy.pack(fill="x", pady=(0, 14))

        self.anticapture_switch = self._add_settings_row(
            parent=grp_privacy,
            badge=self.settings_badges["capture"],
            title="Hide from Screen Capture",
            subtitle="Invisible in screenshots, Teams, Zoom, and OBS shares",
            command=self._on_toggle_anticapture,
            default_on=True,
            show_divider=True,
        )

        self.disguise_switch, self.disguise_sub_lbl = self._add_settings_row(
            parent=grp_privacy,
            badge=self.settings_badges["disguise"],
            title="Disguise Window Identity",
            subtitle=f'Shown as "{self.disguise_name}"',
            command=self._on_toggle_disguise,
            default_on=True,
            show_divider=False,
            return_sub_label=True,
            extra_action=(self.icon_refresh, self.cycle_disguise_identity),
        )

        # Group 3: Keyboard Shortcuts Card
        ctk.CTkLabel(
            self.settings_view,
            text="Global Shortcuts",
            font=self.font_section,
            text_color=self.CLR_SECONDARY,
            height=18,
            anchor="w",
        ).pack(fill="x", padx=2, pady=(0, 6))

        grp_keys = ctk.CTkFrame(
            self.settings_view,
            corner_radius=14,
            fg_color=self.CLR_CARD,
            border_width=1,
            border_color=self.CLR_BORDER,
        )
        grp_keys.pack(fill="x")

        keys_row = ctk.CTkFrame(grp_keys, fg_color="transparent")
        keys_row.pack(fill="x", padx=14, pady=12)
        keys_row.columnconfigure((0, 1, 2), weight=1, uniform="keys")

        shortcuts = [
            ("F6", "Start / Stop"),
            ("F8", "Quick Hide"),
            ("Esc", "Send to Tray"),
        ]
        for idx, (key_txt, desc_txt) in enumerate(shortcuts):
            cell = ctk.CTkFrame(keys_row, fg_color="transparent")
            cell.grid(row=0, column=idx, sticky="ew")

            cap = ctk.CTkLabel(
                cell,
                text=key_txt,
                font=self.font_caption_bold,
                fg_color=self.CLR_PILL_BG,
                text_color=self.CLR_INK,
                corner_radius=6,
                width=36,
                height=24,
            )
            cap.pack(side="left", padx=(4, 7))

            ctk.CTkLabel(
                cell,
                text=desc_txt,
                font=self.font_sub,
                text_color=self.CLR_SECONDARY,
                anchor="w",
            ).pack(side="left")

    def _add_settings_row(
        self,
        parent: ctk.CTkFrame,
        badge: ctk.CTkImage,
        title: str,
        subtitle: str,
        command: Callable,
        default_on: bool = True,
        show_divider: bool = False,
        return_sub_label: bool = False,
        extra_action: Optional[Tuple[Optional[ctk.CTkImage], Callable]] = None,
    ):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(row, image=badge, text="", width=30, height=30).pack(side="left", padx=(0, 12))

        txt_col = ctk.CTkFrame(row, fg_color="transparent")
        txt_col.pack(side="left", fill="x", expand=True)

        t_lbl = ctk.CTkLabel(
            txt_col,
            text=title,
            font=self.font_card_title,
            text_color=self.CLR_INK,
            height=20,
            anchor="w",
        )
        t_lbl.pack(fill="x")

        s_lbl = ctk.CTkLabel(
            txt_col,
            text=subtitle,
            font=self.font_sub,
            text_color=self.CLR_SECONDARY,
            height=17,
            anchor="w",
        )
        s_lbl.pack(fill="x", pady=(1, 0))

        sw = ctk.CTkSwitch(
            row,
            text="",
            width=44,
            switch_width=42,
            switch_height=22,
            fg_color=("#D1D1D6", "#39393D"),
            progress_color=self.CLR_GREEN,
            button_color="#FFFFFF",
            button_hover_color="#F5F5F7",
            command=command,
        )
        sw.pack(side="right", padx=(8, 0))
        if default_on:
            sw.select()

        if extra_action is not None:
            act_icon, act_cmd = extra_action
            ctk.CTkButton(
                row,
                text="",
                image=act_icon,
                width=28,
                height=26,
                corner_radius=7,
                fg_color=self.CLR_PILL_BG,
                hover_color=self.CLR_PILL_HOVER,
                command=act_cmd,
            ).pack(side="right", padx=(4, 0))

        # Clicking the text area toggles the switch effortlessly
        def _toggle_from_row(_e=None):
            sw.toggle()

        for w in (txt_col, t_lbl, s_lbl):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", _toggle_from_row)

        if show_divider:
            div = ctk.CTkFrame(parent, height=1, fg_color=self.CLR_DIVIDER)
            div.pack(fill="x", padx=(56, 14))

        if return_sub_label:
            return sw, s_lbl
        return sw

    # ------------------------------------------------------------------
    # Persistent Bottom Action Dock
    # ------------------------------------------------------------------
    def _build_bottom_dock(self):
        dock = ctk.CTkFrame(self, fg_color="transparent")
        dock.pack(fill="x", side="bottom", padx=20, pady=(4, 16))

        self.action_btn = ctk.CTkButton(
            dock,
            text="  Start Session   ·   F6",
            image=self.icon_play,
            compound="left",
            font=self.font_cta,
            height=46,
            corner_radius=12,
            fg_color=self.CLR_BLUE,
            hover_color=self.CLR_BLUE_HOVER,
            text_color="#FFFFFF",
            command=self.toggle_mover,
        )
        self.action_btn.pack(fill="x")

    # ------------------------------------------------------------------
    # System Tray & Close Sheet
    # ------------------------------------------------------------------
    def _current_identity_label(self) -> str:
        return self.disguise_name if self.disguise_enabled else f"Input Host {APP_VERSION}"

    def _init_tray_icon(self):
        menu = pystray.Menu(
            pystray.MenuItem("Open Window", self._tray_show_window, default=True),
            pystray.MenuItem(
                lambda text: "Stop Session (F6)" if self.engine.is_running else "Start Session (F6)",
                self._tray_toggle_mover,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self.quit_completely),
        )

        self.tray_icon = pystray.Icon(
            "SystemInputHost",
            create_tray_image("idle", anonymous=self.disguise_enabled),
            f"{self._current_identity_label()} (Ready)",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _update_tray_state(self, status: str):
        if self.tray_icon:
            try:
                self.tray_icon.icon = create_tray_image(status, anonymous=self.disguise_enabled)
                state_str = "Active" if status == "running" else "Ready"
                self.tray_icon.title = f"{self._current_identity_label()} ({state_str})"
            except Exception:
                pass

    def _tray_show_window(self, icon=None, item=None):
        self.after(0, self.restore_from_background)

    def _tray_toggle_mover(self, icon=None, item=None):
        self.after(0, self.toggle_mover)

    def hide_to_background(self):
        self.withdraw()

    def restore_from_background(self):
        self.deiconify()
        self.lift()
        self.focus_force()
        self.after(30, self._sync_native_window_effects)

    def _on_window_close_clicked(self):
        if hasattr(self, "_close_dialog") and self._close_dialog and self._close_dialog.winfo_exists():
            self._close_dialog.lift()
            self._close_dialog.focus_force()
            return
        self._show_close_dialog()

    def _show_close_dialog(self):
        dialog = ctk.CTkToplevel(self)
        self._close_dialog = dialog
        dialog.title(self._current_identity_label())
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color=self.CLR_CARD)

        is_dark = self.current_theme == "Dark"
        dialog.after(
            25,
            lambda: (
                apply_apple_window_chrome(dialog, is_dark=is_dark, caption_hex="#212124" if is_dark else "#FFFFFF"),
                set_window_capture_excluded(dialog, self.anti_capture_enabled),
            ),
        )

        ico_file = get_resource_path("app_icon.ico")
        if not os.path.exists(ico_file):
            ico_file = get_resource_path(os.path.join("assets", "mouse.ico"))
        if os.path.exists(ico_file):
            try:
                dialog.iconbitmap(ico_file)
            except Exception:
                pass

        content = ctk.CTkFrame(dialog, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=22, pady=(12, 16))

        ctk.CTkLabel(
            content,
            text="Keep Running in Tray?",
            font=self.font_hero_title,
            text_color=self.CLR_INK,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        ctk.CTkLabel(
            content,
            text="Hide silently to the system tray (press F8 anytime), or quit completely.",
            font=self.font_body,
            text_color=self.CLR_SECONDARY,
            justify="left",
            wraplength=365,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        btn_row = ctk.CTkFrame(content, fg_color="transparent")
        btn_row.pack(fill="x")

        def on_quit():
            dialog.destroy()
            self.quit_completely()

        def on_minimize():
            dialog.destroy()
            self.hide_to_background()

        def on_cancel():
            dialog.destroy()

        dialog.protocol("WM_DELETE_WINDOW", on_cancel)
        dialog.bind("<Escape>", lambda e: on_cancel())

        ctk.CTkButton(
            btn_row,
            text="Keep in Tray",
            font=self.font_body_medium,
            width=120,
            height=34,
            corner_radius=9,
            fg_color=self.CLR_BLUE,
            hover_color=self.CLR_BLUE_HOVER,
            text_color="#FFFFFF",
            command=on_minimize,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            btn_row,
            text="Quit",
            font=self.font_body_medium,
            width=76,
            height=34,
            corner_radius=9,
            fg_color=self.CLR_RED,
            hover_color=self.CLR_RED_HOVER,
            text_color="#FFFFFF",
            command=on_quit,
        ).pack(side="right", padx=4)

        ctk.CTkButton(
            btn_row,
            text="Cancel",
            font=self.font_body,
            width=76,
            height=34,
            corner_radius=9,
            fg_color=self.CLR_PILL_BG,
            hover_color=self.CLR_PILL_HOVER,
            text_color=self.CLR_INK,
            command=on_cancel,
        ).pack(side="right", padx=(0, 4))

        self.update_idletasks()
        dlg_w, dlg_h = 410, 140
        pos_x = max(0, self.winfo_x() + (self.winfo_width() - dlg_w) // 2)
        pos_y = max(0, self.winfo_y() + (self.winfo_height() - dlg_h) // 2)
        dialog.geometry(f"{dlg_w}x{dlg_h}+{pos_x}+{pos_y}")

    def quit_completely(self, icon=None, item=None):
        self.stop_mover()
        try:
            self.hotkey_thread.stop()
        except Exception:
            pass
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.destroy()

    # ------------------------------------------------------------------
    # State Updates, Theme, & Engine Callbacks
    # ------------------------------------------------------------------
    def _tick_telemetry(self):
        try:
            moves = self.engine.move_count
            if self.engine.is_running and self.current_status == "running":
                rem, total = self.engine.get_countdown()
                pct = max(0.05, min(1.0, 1.0 - (rem / max(0.5, total))))
                self.countdown_bar.set(pct)
                text = f"Next in {max(0, int(round(rem)))}s  •  {moves} {'nudge' if moves == 1 else 'nudges'}"
            else:
                idle_s = int(get_system_idle_seconds())
                self.countdown_bar.set(0.0)
                text = f"Idle {idle_s}s  •  {moves} {'nudge' if moves == 1 else 'nudges'}"

            if text != self._last_telemetry_str:
                self._last_telemetry_str = text
                self.telemetry_lbl.configure(text=text)
        except Exception:
            pass
        self.after(200, self._tick_telemetry)

    def toggle_theme(self):
        if self.current_theme == "Light":
            self.current_theme = "Dark"
            ctk.set_appearance_mode("Dark")
            self.theme_btn.configure(image=self.icon_sun)
        else:
            self.current_theme = "Light"
            ctk.set_appearance_mode("Light")
            self.theme_btn.configure(image=self.icon_moon)
        self._refresh_mode_cards()
        self._refresh_chip_buttons()
        self.switch_tab(self.active_tab)
        self.after(30, self._sync_native_window_effects)

    def select_mode(self, mode_val: str):
        self.selected_mode = mode_val
        self.engine.mode = mode_val
        self._refresh_mode_cards()

    def set_interval(self, seconds: int):
        self.slider.set(seconds)
        self._on_slider_change(seconds)

    def _on_slider_change(self, val):
        sec = int(val)
        self.freq_val_lbl.configure(text=f"Every ~{sec} sec")
        self.engine.interval_seconds = float(sec)
        self._refresh_chip_buttons()

    def _on_toggle_awake(self):
        self.engine.keep_awake = bool(self.awake_switch.get())
        if self.engine.is_running:
            set_keep_awake(self.engine.keep_awake)

    def _on_toggle_autopause(self):
        self.engine.auto_pause_on_user = bool(self.autopause_switch.get())

    def _refresh_privacy_pill(self):
        if self.anti_capture_enabled or self.disguise_enabled:
            self.privacy_pill.configure(
                text="Protected",
                fg_color=("#E4F8EB", "#0F3820"),
                hover_color=("#D0F2DC", "#154A2B"),
                text_color=("#1D8348", "#30D158"),
            )
        else:
            self.privacy_pill.configure(
                text="Visible",
                fg_color=self.CLR_PILL_BG,
                hover_color=self.CLR_PILL_HOVER,
                text_color=self.CLR_SECONDARY,
            )

    def cycle_disguise_identity(self):
        idx = DISGUISE_IDENTITIES.index(self.disguise_name) if self.disguise_name in DISGUISE_IDENTITIES else 0
        self.disguise_name = DISGUISE_IDENTITIES[(idx + 1) % len(DISGUISE_IDENTITIES)]
        self.disguise_sub_lbl.configure(text=f'Shown as "{self.disguise_name}"')
        if self.disguise_enabled:
            self._apply_identity()

    def _apply_identity(self):
        lbl = self._current_identity_label()
        self.title(lbl)
        self.app_title_lbl.configure(text=self.disguise_name if self.disguise_enabled else "Input Host")
        status = "running" if self.engine.is_running else "idle"
        self._update_tray_state(status)

    def _on_toggle_disguise(self):
        self.disguise_enabled = bool(self.disguise_switch.get())
        self._apply_identity()
        self._refresh_privacy_pill()

    def _on_toggle_anticapture(self):
        self.anti_capture_enabled = bool(self.anticapture_switch.get())
        set_window_capture_excluded(self, self.anti_capture_enabled)
        self._refresh_privacy_pill()

    def _on_global_hotkey(self):
        self.after(0, self.toggle_mover)

    def _on_panic_hotkey(self):
        self.after(0, self.hide_to_background)

    def toggle_mover(self):
        if self.engine.is_running:
            self.stop_mover()
        else:
            self.start_mover()

    def start_mover(self):
        self.engine.mode = self.selected_mode
        self.engine.interval_seconds = float(int(self.slider.get()))
        self.engine.keep_awake = bool(self.awake_switch.get())
        self.engine.auto_pause_on_user = bool(self.autopause_switch.get())

        self.start_time = time.time()
        self.engine.start()

        self.action_btn.configure(
            text="  Stop Session   ·   F6",
            image=self.icon_stop,
            compound="left",
            fg_color=self.CLR_RED,
            hover_color=self.CLR_RED_HOVER,
        )
        self._update_hero_ui("running")
        self._update_tray_state("running")

    def stop_mover(self):
        self.engine.stop()
        self.start_time = None
        self.action_btn.configure(
            text="  Start Session   ·   F6",
            image=self.icon_play,
            compound="left",
            fg_color=self.CLR_BLUE,
            hover_color=self.CLR_BLUE_HOVER,
        )
        self._update_hero_ui("stopped")
        self._update_tray_state("idle")

    def _on_engine_move(self, x: int, y: int):
        pass

    def _on_engine_status_change(self, status: str):
        self.after(0, lambda: self._update_hero_ui(status))

    def _update_hero_ui(self, status: str):
        self.current_status = status
        if status == "running":
            self.hero_orb_lbl.configure(image=self.orb_active)
            self.hero_title.configure(text="Keeping PC Active")
            self.hero_desc.configure(text="Simulating natural activity. Move your mouse anytime to take over.")
            self.countdown_bar.configure(progress_color=self.CLR_GREEN)
        elif status == "standby":
            self.hero_orb_lbl.configure(image=self.orb_standby)
            self.hero_title.configure(text="Standing By")
            self.hero_desc.configure(text="You're actively working. Waiting silently until your PC goes idle.")
            self.countdown_bar.configure(progress_color=self.CLR_BLUE)
        elif status == "user_paused":
            self.hero_orb_lbl.configure(image=self.orb_paused)
            self.hero_title.configure(text="Paused for You")
            self.hero_desc.configure(text="Detected your hand on the mouse. Resuming automatically when idle.")
            self.countdown_bar.configure(progress_color=self.CLR_AMBER)
        else:
            self.hero_orb_lbl.configure(image=self.orb_idle)
            self.hero_title.configure(text="Ready")
            self.hero_desc.configure(text="Press Start or F6 anytime to prevent sleep and away status.")
            self.countdown_bar.configure(progress_color=self.CLR_BLUE)
            self.countdown_bar.set(0.0)


def run_app(start_minimized: bool = False):
    try:
        app = ModernMouseMoverApp(start_minimized=start_minimized)
        app.mainloop()
    except KeyboardInterrupt:
        pass
    except Exception:
        pass


if __name__ == "__main__":
    run_app()
