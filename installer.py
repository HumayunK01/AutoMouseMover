"""
installer.py
Windows Per-User Installer & Uninstaller for Windows Input Device Host (WinInputHost).
Handles installation to %LOCALAPPDATA%\\Programs\\WinInputHost, Windows Installed Apps
registry registration, Start Menu / Desktop shortcuts, Startup entry, and clean removal.
"""

import os
import shutil
import subprocess
import sys
import winreg
from typing import Optional

APP_ID = "WinInputHost"
APP_DISPLAY_NAME = "Windows Input Device Host"
APP_VERSION = "2.0.0"
APP_PUBLISHER = "Windows Device Services"
EXE_NAME = "WinInputHost.exe"

UNINSTALL_REG_PATH = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_install_dir() -> str:
    local_app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    return os.path.join(local_app_data, "Programs", APP_ID)


def get_installed_exe_path() -> str:
    return os.path.join(get_install_dir(), EXE_NAME)


def get_start_menu_shortcut_path() -> str:
    app_data = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    return os.path.join(app_data, "Microsoft", "Windows", "Start Menu", "Programs", f"{APP_DISPLAY_NAME}.lnk")


def get_desktop_shortcut_path() -> str:
    user_profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    return os.path.join(user_profile, "Desktop", f"{APP_DISPLAY_NAME}.lnk")


def is_installed() -> bool:
    return os.path.isfile(get_installed_exe_path())


def _create_shortcut(
    target_path: str,
    shortcut_path: str,
    description: str = APP_DISPLAY_NAME,
    arguments: str = "",
    icon_path: Optional[str] = None,
):
    os.makedirs(os.path.dirname(shortcut_path), exist_ok=True)
    icon_loc = icon_path or f"{target_path},0"
    work_dir = os.path.dirname(target_path)

    # Escape single quotes for PowerShell
    def ps_esc(s: str) -> str:
        return s.replace("'", "''")

    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{ps_esc(shortcut_path)}'); "
        f"$s.TargetPath = '{ps_esc(target_path)}'; "
        f"$s.WorkingDirectory = '{ps_esc(work_dir)}'; "
        f"$s.IconLocation = '{ps_esc(icon_loc)}'; "
        f"$s.Description = '{ps_esc(description)}'; "
        f"$s.Arguments = '{ps_esc(arguments)}'; "
        "$s.Save()"
    )
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        check=True,
        creationflags=creation_flags,
    )


def _register_uninstall(install_dir: str, exe_path: str):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_DISPLAY_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, APP_PUBLISHER)
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, install_dir)
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, f"{exe_path},0")
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{exe_path}" --uninstall')
        winreg.SetValueEx(key, "QuietUninstallString", 0, winreg.REG_SZ, f'"{exe_path}" --uninstall --quiet')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def _set_startup_entry(exe_path: Optional[str]):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH) as key:
        if exe_path:
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, f'"{exe_path}" --minimized --autostart')
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass


def resolve_source_executable() -> Optional[str]:
    """Finds the WinInputHost.exe binary to install (either running frozen exe or dist/WinInputHost.exe)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for candidate in (
        os.path.join(base_dir, "dist", EXE_NAME),
        os.path.join(base_dir, EXE_NAME),
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def install_application(
    source_exe: Optional[str] = None,
    desktop_shortcut: bool = True,
    start_menu_shortcut: bool = True,
    run_at_startup: bool = False,
) -> str:
    """
    Installs WinInputHost.exe into %LOCALAPPDATA%\\Programs\\WinInputHost,
    registers it in Windows Installed Apps, and creates shortcuts.
    Returns the installed executable path.
    """
    src = source_exe or resolve_source_executable()
    if not src or not os.path.isfile(src):
        raise FileNotFoundError(f"{EXE_NAME} was not found. Build it first or run from {EXE_NAME}.")

    install_dir = get_install_dir()
    os.makedirs(install_dir, exist_ok=True)
    dest_exe = get_installed_exe_path()

    if os.path.abspath(src).lower() != os.path.abspath(dest_exe).lower():
        shutil.copy2(src, dest_exe)

    _register_uninstall(install_dir, dest_exe)

    if start_menu_shortcut:
        _create_shortcut(dest_exe, get_start_menu_shortcut_path(), APP_DISPLAY_NAME)

    if desktop_shortcut:
        _create_shortcut(dest_exe, get_desktop_shortcut_path(), APP_DISPLAY_NAME)

    _set_startup_entry(dest_exe if run_at_startup else None)
    return dest_exe


def uninstall_application(schedule_self_delete: bool = True):
    """
    Removes Windows Installed Apps entry, Startup entry, shortcuts,
    and the installation directory.
    """
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH)
    except FileNotFoundError:
        pass

    _set_startup_entry(None)

    for shortcut in (get_start_menu_shortcut_path(), get_desktop_shortcut_path()):
        if os.path.isfile(shortcut):
            try:
                os.remove(shortcut)
            except OSError:
                pass

    install_dir = get_install_dir()
    if os.path.isdir(install_dir):
        if schedule_self_delete and getattr(sys, "frozen", False) and os.path.abspath(sys.executable).lower().startswith(install_dir.lower()):
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.Popen(
                ["cmd", "/c", f'ping 127.0.0.1 -n 3 >nul & rmdir /s /q "{install_dir}"'],
                creationflags=creation_flags,
            )
        else:
            shutil.rmtree(install_dir, ignore_errors=True)


def run_setup_wizard():
    """Launches an Apple-inspired GUI Windows Installer / Uninstaller wizard."""
    import customtkinter as ctk
    import tkinter.font as tkfont
    from app import apply_apple_window_chrome, create_squircle_badge, get_resource_path

    ctk.set_appearance_mode("Light")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    root.title(f"{APP_DISPLAY_NAME} Installer")
    win_w, win_h = 455, 365
    root.geometry(f"{win_w}x{win_h}")
    root.resizable(False, False)
    root.configure(fg_color="#F5F5F7")

    ico_file = get_resource_path("app_icon.ico")
    if os.path.exists(ico_file):
        try:
            root.iconbitmap(ico_file)
        except Exception:
            pass

    fams = set(tkfont.families())
    disp_f = "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else "Segoe UI"
    text_f = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"

    font_title = ctk.CTkFont(family=disp_f, size=18, weight="bold")
    font_row = ctk.CTkFont(family=text_f, size=13, weight="bold")
    font_sub = ctk.CTkFont(family=text_f, size=11)
    font_btn = ctk.CTkFont(family=disp_f, size=13, weight="bold")

    installed = is_installed()
    src_exe = resolve_source_executable()

    frame = ctk.CTkFrame(root, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=22, pady=(18, 18))

    # Header with Squircle Badge
    hdr = ctk.CTkFrame(frame, fg_color="transparent")
    hdr.pack(fill="x", pady=(0, 14))

    app_badge = create_squircle_badge("compass", "#007AFF", "#0A84FF", badge_size=40, glyph_size=22)
    ctk.CTkLabel(hdr, image=app_badge, text="", width=40, height=40).pack(side="left", padx=(0, 12))

    hdr_txt = ctk.CTkFrame(hdr, fg_color="transparent")
    hdr_txt.pack(side="left", fill="x", expand=True)

    ctk.CTkLabel(
        hdr_txt,
        text=APP_DISPLAY_NAME,
        font=font_title,
        text_color="#1D1D1F",
        height=22,
        anchor="w",
    ).pack(fill="x")

    status_prefix = "Installed at" if installed else "Installs to"
    ctk.CTkLabel(
        hdr_txt,
        text=f"{status_prefix} {get_install_dir()}",
        font=font_sub,
        text_color="#6E6E73",
        height=18,
        anchor="w",
    ).pack(fill="x", pady=(2, 0))

    # Grouped Options Card
    card = ctk.CTkFrame(
        frame,
        corner_radius=14,
        fg_color="#FFFFFF",
        border_width=1,
        border_color="#E5E5EA",
    )
    card.pack(fill="x", pady=(0, 10))

    def add_opt_row(title: str, subtitle: str, default_val: bool, divider: bool):
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=10)

        col = ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left", fill="x", expand=True)

        t_l = ctk.CTkLabel(col, text=title, font=font_row, text_color="#1D1D1F", height=20, anchor="w")
        t_l.pack(fill="x")
        s_l = ctk.CTkLabel(col, text=subtitle, font=font_sub, text_color="#6E6E73", height=17, anchor="w")
        s_l.pack(fill="x", pady=(1, 0))

        sw = ctk.CTkSwitch(
            row,
            text="",
            width=44,
            switch_width=42,
            switch_height=22,
            fg_color="#D1D1D6",
            progress_color="#34C759",
            button_color="#FFFFFF",
            button_hover_color="#F5F5F7",
        )
        sw.pack(side="right", padx=(8, 0))
        if default_val:
            sw.select()

        for w in (col, t_l, s_l):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda _e, s=sw: s.toggle())

        if divider:
            ctk.CTkFrame(card, height=1, fg_color="#EFEFF4").pack(fill="x", padx=16)
        return sw

    desktop_sw = add_opt_row("Desktop Shortcut", "Place a quick-launch icon on your Desktop", True, True)
    start_menu_sw = add_opt_row("Start Menu Entry", "Register in Windows Start Menu & Installed Apps", True, True)
    startup_sw = add_opt_row("Start on Sign-In", "Launch silently in the system tray when Windows starts", False, False)

    msg_lbl = ctk.CTkLabel(frame, text="", font=font_sub, text_color="#1D8348", anchor="w")
    msg_lbl.pack(fill="x", pady=(2, 4))

    btn_row = ctk.CTkFrame(frame, fg_color="transparent")
    btn_row.pack(fill="x", side="bottom")

    def on_install():
        try:
            dest = install_application(
                source_exe=src_exe,
                desktop_shortcut=bool(desktop_sw.get()),
                start_menu_shortcut=bool(start_menu_sw.get()),
                run_at_startup=bool(startup_sw.get()),
            )
            msg_lbl.configure(text="Installed cleanly. Launching application...", text_color="#1D8348")
            root.update()
            creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            subprocess.Popen([dest], creationflags=creation_flags)
            root.after(650, root.destroy)
        except Exception as exc:
            msg_lbl.configure(text=f"Installation failed: {exc}", text_color="#D70015")

    def on_uninstall():
        try:
            uninstall_application(schedule_self_delete=True)
            msg_lbl.configure(text="Removed from this PC.", text_color="#1D8348")
            root.after(750, root.destroy)
        except Exception as exc:
            msg_lbl.configure(text=f"Uninstall failed: {exc}", text_color="#D70015")

    ctk.CTkButton(
        btn_row,
        text="Update Installation" if installed else "Install",
        font=font_btn,
        height=38,
        width=155 if installed else 130,
        corner_radius=10,
        fg_color="#007AFF",
        hover_color="#0062CC",
        text_color="#FFFFFF",
        command=on_install,
    ).pack(side="right", padx=(8, 0))

    if installed:
        ctk.CTkButton(
            btn_row,
            text="Uninstall",
            font=font_btn,
            height=38,
            width=100,
            corner_radius=10,
            fg_color="#FF3B30",
            hover_color="#D70015",
            text_color="#FFFFFF",
            command=on_uninstall,
        ).pack(side="right")

    root.update_idletasks()
    sw_w = root.winfo_screenwidth()
    sw_h = root.winfo_screenheight()
    root.geometry(f"{win_w}x{win_h}+{max(0, (sw_w - win_w) // 2)}+{max(0, (sw_h - win_h) // 2)}")
    root.after(30, lambda: apply_apple_window_chrome(root, is_dark=False, caption_hex="#F5F5F7"))
    root.mainloop()
