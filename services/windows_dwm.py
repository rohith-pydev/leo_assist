"""Native Windows 10/11 DWM, User32, fullscreen detection, and Startup integration.

All Win32 calls are guarded so that failures or non-Windows environments degrade
safely without crashing the UI.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

# DWM attributes (Windows 10 1809+ / Windows 11 22H2+)
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_SYSTEMBACKDROP_TYPE = 38

DWMWCP_ROUND = 2
DWMSBT_TRANSIENTWINDOW = 3  # Acrylic backdrop on Windows 11 22H2+

# Win32 Extended Window Styles
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000

# SetWindowCompositionAttribute (Windows 10 Acrylic fallback)
WCA_ACCENT_POLICY = 19
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
ACCENT_ENABLE_BLURBEHIND = 3

# SHQueryUserNotificationState values
QUNS_BUSY = 2
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),
        ("AnimationId", ctypes.c_int),
    ]


class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


def _windows_build_number() -> int:
    if not IS_WINDOWS:
        return 0
    try:
        return sys.getwindowsversion().build
    except Exception:
        return 0


def apply_island_window_effects(
    hwnd: int,
    enable_blur: bool = False,
    show_in_taskbar: bool = False,
    no_activate: bool = True,
) -> dict[str, bool]:
    """Apply native Windows DWM glass blur, dark mode, and non-focus-stealing flags.

    Returns a dictionary of which native effects succeeded.
    """
    results = {
        "dark_mode": False,
        "backdrop_blur": False,
        "ex_styles": False,
    }
    if not IS_WINDOWS or not hwnd:
        return results

    try:
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi

        # 1. Extended window styles: toolwindow (hide from taskbar) + no-activate
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if not show_in_taskbar:
            ex_style |= WS_EX_TOOLWINDOW
        else:
            ex_style &= ~WS_EX_TOOLWINDOW
        if no_activate:
            ex_style |= WS_EX_NOACTIVATE
        else:
            ex_style &= ~WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
        # Ensure topmost z-order, repaint frame cache, and force window visibility
        HWND_TOPMOST = -1
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020
        SWP_SHOWWINDOW = 0x0040
        user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW,
        )
        results["ex_styles"] = True

        # 2. Immersive Dark Mode hint
        dark = ctypes.c_int(1)
        hr = dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(dark),
            ctypes.sizeof(dark),
        )
        results["dark_mode"] = hr == 0

        # Note: We do NOT apply rectangular DWM blur behind to transparent shaped HUDs
        # because Windows DWM renders a murky gray rectangle across the transparent padding.
        # Our custom QPainter draws pure OLED glass with crystal-clear margins.
        results["backdrop_blur"] = False
    except Exception:
        pass

    return results


def is_fullscreen_app_active(own_hwnd: int = 0) -> bool:
    """Detect whether another application is currently running in exclusive or borderless fullscreen."""
    if not IS_WINDOWS:
        return False

    try:
        shell32 = ctypes.windll.shell32
        state = ctypes.c_int(0)
        if shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            if state.value in (QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE):
                return True

        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or fg == own_hwnd:
            return False

        # Ignore desktop shell windows (Progman / WorkerW)
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(fg, cls_buf, 256)
        if cls_buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False

        win_rect = RECT()
        if not user32.GetWindowRect(fg, ctypes.byref(win_rect)):
            return False

        # Compare against the monitor containing the foreground window
        monitor = user32.MonitorFromWindow(fg, 2)  # MONITOR_DEFAULTTONEAREST
        if not monitor:
            return False

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", RECT),
                ("rcWork", RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            return False

        m = mi.rcMonitor
        return (
            win_rect.left <= m.left
            and win_rect.top <= m.top
            and win_rect.right >= m.right
            and win_rect.bottom >= m.bottom
        )
    except Exception:
        return False


def get_foreground_app_info(own_hwnd: int = 0) -> tuple[str, str]:
    """Return (process_name, window_title) of the active foreground Windows app."""
    if not IS_WINDOWS:
        return ("", "")

    try:
        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or fg == own_hwnd:
            return ("", "")

        length = user32.GetWindowTextLengthW(fg)
        title = ""
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(fg, buf, length + 1)
            title = buf.value.strip()

        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        proc_name = ""
        if pid.value:
            try:
                import psutil

                proc_name = psutil.Process(pid.value).name()
            except Exception:
                proc_name = ""
        return (proc_name, title)
    except Exception:
        return ("", "")


RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "WindowsDynamicIsland"


def get_start_with_windows() -> bool:
    """Check whether Windows Dynamic Island is registered in HKCU Run."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_REG_NAME)
            return True
    except Exception:
        return False


def set_start_with_windows(enable: bool, entry_script: Path | None = None) -> bool:
    """Enable or disable automatic launch on Windows sign-in."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"'
                else:
                    pythonw = Path(sys.executable).with_name("pythonw.exe")
                    exe = pythonw if pythonw.exists() else Path(sys.executable)
                    script = entry_script or (Path(__file__).resolve().parent.parent / "main.py")
                    cmd = f'"{exe}" "{script}"'
                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
