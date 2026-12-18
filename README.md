# <img src="assets/app_icon.png" width="32" valign="middle" alt="WinInputHost Icon" /> Windows Input Device Host (`WinInputHost`)

[![CI](https://github.com/HumayunK01/AutoMouseMover/actions/workflows/ci.yml/badge.svg)](https://github.com/HumayunK01/AutoMouseMover/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/Version-v2.1-007AFF.svg)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D6.svg)](https://microsoft.com/windows)
[![Offline Safe](https://img.shields.io/badge/Network-100%25%20Offline%20(Zero%20Telemetry)-34C759.svg)](#)

> An anonymous, installable Windows utility with an Apple-inspired interface for natural cursor kinematics and system idle prevention.

**Windows Input Device Host (`WinInputHost`)** prevents unwanted system sleep, screen locks, and idle states without robotic cursor patterns or obvious window footprints. Built around native Win32 `SendInput` relative deltas, OS idle-time awareness (`GetLastInputInfo`), anti-screen-capture window affinity (`WDA_EXCLUDEFROMCAPTURE`), and a clean macOS System Settings–inspired UI, it stays out of your way while you work.

---

## ✨ Highlights & Capabilities

### 🍎 Apple-Inspired, Intuitive Interface
- **Segmented Two-Tab Navigation (`Control` | `Privacy & Settings`)**: Everyday controls live on a clean primary view, while power, handoff, and stealth options are organized into macOS-style grouped settings cards with 4× supersampled squircle icon badges and Apple Green switches.
- **Control Center Live Status Card**: Displays a glowing status orb (**Ready**, **Keeping PC Active**, **Standing By**, **Paused for You**), live nudge counter, OS idle readout, and a smooth progress bar tracking the countdown to the next movement.
- **Native Windows 11 DWM Chrome Sync**: Dynamically matches the native window titlebar color and rounded window corners (`DwmSetWindowAttribute`) to Light (`#F5F5F7`) and Dark (`#161618`) modes using `Segoe UI Variable` typography.

### 🕵️ Anonymity & Anti-Detection
- **Invisible to Screen Capture (`WDA_EXCLUDEFROMCAPTURE`)**: Uses Win32 `SetWindowDisplayAffinity` so the main window and dialogs do not appear in screenshots (`Win+Shift+S`), Snipping Tool, OBS, or screen shares (Teams, Zoom, Slack).
- **Disguised Identity & PE Metadata**: Compiles as `WinInputHost.exe` (`Windows Input Device Host`) with Windows-style PE version metadata, a neutral `AppUserModelID`, a minimal system-ring tray icon, and rotatable window titles (`Input Device Host`, `Display Calibration Host`, `HID Touchpad Service`, `Desktop Audio Monitor`, `System Power Host`).
- **Hardware-Like Win32 `SendInput` Kinematics**: Replaces `SetCursorPos` teleportation with relative `INPUT_MOUSE` (`MOUSEEVENTF_MOVE`) deltas, asymmetric Fitts's Law acceleration/deceleration curves, subtle mid-flight hand micro-tremor, variable polling intervals, Gaussian timing jitter, and occasional natural overshoot + settle-back.
- **Zero Disk & Network Footprint**: 100% offline with zero sockets, analytics, or crash log files written to disk.

### 📦 Installable Windows Application
- **Built-In GUI & CLI Installer**: Installs per-user to `%LOCALAPPDATA%\Programs\WinInputHost` (no UAC or admin rights required), registers in **Windows Settings → Apps → Installed Apps**, creates Start Menu and Desktop shortcuts, and optionally launches silently in the system tray on Windows sign-in (`--minimized`).

---

## 🎯 Movement Styles

| Style | Behavior | Best For |
| :--- | :--- | :--- |
| **👻 Smart Idle** *(Default)* | Queries `GetLastInputInfo` and stays completely silent while you type or move; nudges only when idle. | Seamless all-day background use with minimal synthetic input. |
| **🛡️ Subtle Nudge** | Non-repeating 1–3 px organic micro-drift in place with imperfect drift-back (zero bounce signature). | Reading, presentations, dashboards, or full-screen video. |
| **🌬️ Natural Glide** | Asymmetric cubic Bézier trajectories across safe workspace bounds with micro-tremor and variable polling. | Realistic human pointer motion across single or multi-monitor setups. |
| **🪐 Gentle Orbit** | Smooth, randomized elliptical drift around the current cursor position. | Continuous, visible keep-awake indication. |

---

## ⌨️ Global Keyboard Shortcuts

| Shortcut | Scope | Action |
| :---: | :---: | :--- |
| **`F6`** | Global (any app) | **Start / Stop** session |
| **`F8`** | Global (any app) | **Quick Hide** (instantly hides window from screen & taskbar to system tray) |
| **`Esc`** | App focused | **Send to Tray** |
| **`Space`** | App focused | **Start / Stop** session |

---

## 📥 Installation & Usage

### Option 1: Built-In Windows Installer Wizard (Recommended)

1. Build or download `WinInputHost.exe` and double-click **`install.bat`** (or run `WinInputHost.exe --setup`).
2. Toggle your preferences (**Desktop Shortcut**, **Start Menu Entry**, **Start on Sign-In**) and click **Install**.
3. To uninstall at any time, open **Windows Settings → Apps → Installed Apps → Windows Input Device Host**, or run **`uninstall.bat`** / `WinInputHost.exe --uninstall`.

#### Command-Line Flags
```powershell
WinInputHost.exe              # Launch main application
WinInputHost.exe --minimized  # Launch hidden directly in the Windows system tray
WinInputHost.exe --setup      # Open the graphical Installer / Uninstaller wizard
WinInputHost.exe --install --quiet    # Silent per-user installation
WinInputHost.exe --uninstall --quiet  # Silent uninstallation & cleanup
```

### Option 2: Compile an Inno Setup Installer (`WinInputHostSetup.exe`)

If [Inno Setup](https://jrsoftware.org/isinfo.php) (`iscc`) is installed, you can package `dist\WinInputHost.exe` into a standalone setup installer:

```powershell
pyinstaller WinInputHost.spec --noconfirm
iscc installer\WinInputHost.iss
```

### Option 3: Run & Build from Python Source

```powershell
# 1. Clone the repository
git clone https://github.com/HumayunK01/AutoMouseMover.git
cd AutoMouseMover

# 2. Create virtual environment & install dependencies
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Launch application (or double-click run.bat)
python main.py

# 4. Run unit test suite
python -m unittest discover -s tests -v

# 5. Compile standalone WinInputHost.exe
pyinstaller WinInputHost.spec --noconfirm
```

---

## 🏗️ Architecture & Project Structure

```text
WinInputHost/
├── main.py                  # CLI bootstrap (--setup, --install, --uninstall, --minimized, --quiet)
├── app.py                   # Apple-inspired CustomTkinter UI, DWM chrome sync, anti-capture & tray
├── mover_engine.py          # Win32 SendInput relative dispatch, Fitts kinematics & GetLastInputInfo
├── installer.py             # Per-user installer wizard, HKCU Uninstall/Run registry & shortcuts
├── version_info.txt         # Windows PE VersionInfo resource embedded into WinInputHost.exe
├── WinInputHost.spec        # PyInstaller single-file build specification
├── install.bat              # One-click installer launcher
├── uninstall.bat            # One-click uninstaller launcher
├── run.bat                  # Source launcher (auto-detects .venv or system pythonw)
├── installer/
│   └── WinInputHost.iss     # Inno Setup script for generating WinInputHostSetup.exe
├── assets/                  # Bundled icons, high-DPI graphics, and fallback fonts
├── tests/
│   ├── test_mover_engine.py # Unit tests for kinematics, ABI struct sizes, SendInput & handoff
│   └── test_installer.py    # Unit tests for Windows install/uninstall paths & registry calls
└── .github/workflows/ci.yml # GitHub Actions CI (Python 3.10–3.12 test matrix + EXE build check)
```

---

## 📄 License

Released under the [MIT License](LICENSE).
