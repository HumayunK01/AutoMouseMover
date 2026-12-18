"""
main.py
Main entrypoint for Windows Input Device Host (WinInputHost).
Supports normal launch, --minimized tray startup, --setup GUI installer,
--install, and --uninstall.
"""

import argparse
import ctypes
import os
import sys

# Auto-resolve .venv site-packages if running from global Python
_venv_site_pkgs = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Lib", "site-packages")
if os.path.isdir(_venv_site_pkgs) and _venv_site_pkgs not in sys.path:
    sys.path.insert(0, _venv_site_pkgs)


def _msgbox(title: str, text: str, flags: int = 0x40):
    try:
        return ctypes.windll.user32.MessageBoxW(None, text, title, flags)
    except Exception:
        return 0


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--setup", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--minimized", action="store_true")
    parser.add_argument("--autostart", action="store_true")
    args, _ = parser.parse_known_args()

    if args.setup:
        from installer import run_setup_wizard
        run_setup_wizard()
        return

    if args.install:
        from installer import install_application, APP_DISPLAY_NAME
        dest = install_application()
        if not args.quiet:
            _msgbox(APP_DISPLAY_NAME, f"Installed successfully to:\n{dest}")
        return

    if args.uninstall:
        from installer import uninstall_application, APP_DISPLAY_NAME
        if not args.quiet:
            # MB_YESNO (0x04) | MB_ICONQUESTION (0x20), IDYES = 6
            res = _msgbox(
                f"Uninstall {APP_DISPLAY_NAME}",
                f"Remove {APP_DISPLAY_NAME} and all shortcuts from this PC?",
                0x04 | 0x20,
            )
            if res != 6:
                return
        uninstall_application(schedule_self_delete=True)
        if not args.quiet:
            _msgbox(APP_DISPLAY_NAME, f"{APP_DISPLAY_NAME} has been uninstalled.")
        return

    # Lower process priority to stay invisible in CPU/power monitors
    try:
        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        h_proc = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.kernel32.SetPriorityClass(h_proc, BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass

    # Prevent duplicate background processes in Task Manager
    try:
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\WinInputHost_DeviceMutex")
        ERROR_ALREADY_EXISTS = 183
        if mutex and ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            return
    except Exception:
        pass

    from app import run_app
    run_app(start_minimized=args.minimized, auto_start=args.autostart)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
