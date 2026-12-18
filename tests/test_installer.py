"""
tests/test_installer.py
Unit tests for Windows Input Device Host installer & uninstaller logic.
"""

import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import installer


class TestInstaller(unittest.TestCase):
    def test_paths_under_localappdata_and_appdata(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Users\Test\AppData\Local", "APPDATA": r"C:\Users\Test\AppData\Roaming"}):
            self.assertEqual(installer.get_install_dir(), r"C:\Users\Test\AppData\Local\Programs\WinInputHost")
            self.assertEqual(installer.get_installed_exe_path(), r"C:\Users\Test\AppData\Local\Programs\WinInputHost\WinInputHost.exe")
            self.assertEqual(
                installer.get_start_menu_shortcut_path(),
                r"C:\Users\Test\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Windows Input Device Host.lnk",
            )

    def test_install_and_uninstall_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_exe = os.path.join(tmp, "WinInputHost.exe")
            with open(src_exe, "wb") as f:
                f.write(b"MZ_FAKE_EXE")

            local_app = os.path.join(tmp, "LocalAppData")
            roaming_app = os.path.join(tmp, "AppData")
            profile = os.path.join(tmp, "UserProfile")

            with patch.dict(os.environ, {"LOCALAPPDATA": local_app, "APPDATA": roaming_app, "USERPROFILE": profile}), \
                 patch("installer.winreg.CreateKey") as mock_create_key, \
                 patch("installer.winreg.SetValueEx") as mock_set_val, \
                 patch("installer.winreg.DeleteKey") as mock_del_key, \
                 patch("installer.winreg.DeleteValue") as mock_del_val, \
                 patch("installer.subprocess.run") as mock_subproc:

                mock_create_key.return_value.__enter__.return_value = MagicMock()

                dest = installer.install_application(
                    source_exe=src_exe,
                    desktop_shortcut=True,
                    start_menu_shortcut=True,
                    run_at_startup=True,
                )

                self.assertTrue(os.path.isfile(dest))
                self.assertTrue(installer.is_installed())
                # 2 shortcuts created (Start Menu + Desktop)
                self.assertEqual(mock_subproc.call_count, 2)
                # Registry values written for Uninstall + Run
                self.assertGreaterEqual(mock_set_val.call_count, 9)

                installer.uninstall_application(schedule_self_delete=False)
                self.assertFalse(os.path.isdir(installer.get_install_dir()))
                mock_del_key.assert_called_once()
                mock_del_val.assert_called_once()


if __name__ == "__main__":
    unittest.main()
