"""Background Windows telemetry worker for battery, volume, microphone, and app activity.

Runs off the UI thread and emits typed payloads via IslandEventBus only when
values actually change to minimize CPU and memory overhead.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from typing import Any

from config.settings import AppSettings
from core.event_bus import (
    AppActivityData,
    BatteryData,
    CameraData,
    IslandEventBus,
    MicData,
    NetworkData,
    VolumeData,
)
from services.windows_dwm import get_foreground_app_info, is_fullscreen_app_active

IS_WINDOWS = sys.platform == "win32"


def read_battery_status() -> BatteryData:
    """Read real battery telemetry via psutil or Win32 GetSystemPowerStatus."""
    try:
        import psutil

        batt = psutil.sensors_battery()
        if batt is not None:
            secs = None if batt.secsleft in (None, -1, -2) else int(batt.secsleft)
            pct = max(0, min(100, int(round(batt.percent))))
            status = "Charging" if batt.power_plugged else "On Battery"
            if batt.power_plugged and pct >= 99:
                status = "Fully Charged"
            return BatteryData(
                available=True,
                percent=pct,
                plugged_in=bool(batt.power_plugged),
                seconds_left=secs,
                status_text=status,
            )
    except Exception:
        pass

    if IS_WINDOWS:
        try:
            class SYSTEM_POWER_STATUS(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", ctypes.c_ubyte),
                    ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte),
                    ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong),
                    ("BatteryFullLifeTime", ctypes.c_ulong),
                ]

            sps = SYSTEM_POWER_STATUS()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
                if sps.BatteryFlag != 128 and sps.BatteryLifePercent <= 100:
                    plugged = sps.ACLineStatus == 1
                    pct = int(sps.BatteryLifePercent)
                    secs = None if sps.BatteryLifeTime == 0xFFFFFFFF else int(sps.BatteryLifeTime)
                    return BatteryData(
                        available=True,
                        percent=pct,
                        plugged_in=plugged,
                        seconds_left=secs,
                        status_text="Charging" if plugged else "On Battery",
                    )
                return BatteryData(
                    available=False,
                    percent=100,
                    plugged_in=True,
                    seconds_left=None,
                    status_text="AC Power (No Battery)",
                )
        except Exception:
            pass

    return BatteryData(available=False, status_text="Battery Unavailable")


def read_active_microphone_apps() -> MicData:
    """Inspect Windows ConsentStore registry to detect live microphone usage."""
    if not IS_WINDOWS:
        return MicData(available=False, in_use=False, status_text="Mic Monitor Inactive")

    active_apps: list[str] = []
    try:
        import winreg

        base_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

        def _scan_key(subpath: str) -> None:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subpath) as key:
                    idx = 0
                    while True:
                        try:
                            subname = winreg.EnumKey(key, idx)
                            idx += 1
                        except OSError:
                            break
                        if subname == "NonPackaged":
                            _scan_key(f"{subpath}\\NonPackaged")
                            continue
                        try:
                            with winreg.OpenKey(key, subname) as app_key:
                                start_val, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStart")
                                stop_val, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStop")
                                if int(start_val) > 0 and int(stop_val) == 0:
                                    clean = subname.split("#")[-1].replace(".exe", "")
                                    if "_" in clean and "!" not in clean:
                                        clean = clean.split("_")[0]
                                    active_apps.append(clean or "Active App")
                        except OSError:
                            continue
            except OSError:
                pass

        _scan_key(base_path)
        unique_apps = tuple(dict.fromkeys(active_apps))
        return MicData(
            available=True,
            in_use=bool(unique_apps),
            active_apps=unique_apps,
            status_text=f"Mic: {', '.join(unique_apps[:2])}" if unique_apps else "Mic Idle",
        )
    except Exception:
        return MicData(available=False, in_use=False, status_text="Mic Monitor Inactive")


def read_active_webcam_apps() -> CameraData:
    """Inspect Windows ConsentStore registry to detect live webcam capture."""
    if not IS_WINDOWS:
        return CameraData(available=False, in_use=False, status_text="Camera Monitor Inactive")

    active_apps: list[str] = []
    try:
        import winreg

        base_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam"

        def _scan_key(subpath: str) -> None:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subpath) as key:
                    idx = 0
                    while True:
                        try:
                            subname = winreg.EnumKey(key, idx)
                            idx += 1
                        except OSError:
                            break
                        if subname == "NonPackaged":
                            _scan_key(f"{subpath}\\NonPackaged")
                            continue
                        try:
                            with winreg.OpenKey(key, subname) as app_key:
                                start_val, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStart")
                                stop_val, _ = winreg.QueryValueEx(app_key, "LastUsedTimeStop")
                                if int(start_val) > 0 and int(stop_val) == 0:
                                    clean = subname.split("#")[-1].replace(".exe", "")
                                    if "_" in clean and "!" not in clean:
                                        clean = clean.split("_")[0]
                                    active_apps.append(clean or "Active App")
                        except OSError:
                            continue
            except OSError:
                pass

        _scan_key(base_path)
        unique_apps = tuple(dict.fromkeys(active_apps))
        return CameraData(
            available=True,
            in_use=bool(unique_apps),
            active_apps=unique_apps,
            status_text=f"Camera: {', '.join(unique_apps[:2])}" if unique_apps else "Camera Idle",
        )
    except Exception:
        return CameraData(available=False, in_use=False, status_text="Camera Monitor Inactive")


class WindowsVolumeController:
    """Safe wrapper around Windows Core Audio (pycaw) for reading and setting volume."""

    def __init__(self) -> None:
        self._endpoint: Any = None
        self._device_name: str = ""
        self._available = False
        self._init_com_audio()

    def _init_com_audio(self) -> None:
        if not IS_WINDOWS:
            return
        try:
            import comtypes
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            try:
                comtypes.CoInitialize()
            except Exception:
                pass
            devices = AudioUtilities.GetSpeakers()
            if devices is None:
                self._available = False
                return
            if hasattr(devices, "FriendlyName"):
                self._device_name = str(devices.FriendlyName or "")
            if hasattr(devices, "EndpointVolume"):
                self._endpoint = devices.EndpointVolume
                self._available = True
            elif hasattr(devices, "Activate"):
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                self._endpoint = cast(interface, POINTER(IAudioEndpointVolume))
                self._available = True
        except Exception:
            self._endpoint = None
            self._available = False

    def read(self) -> VolumeData:
        if not self._available or self._endpoint is None:
            return VolumeData(available=False, status_text="Audio Inactive")
        try:
            scalar = float(self._endpoint.GetMasterVolumeLevelScalar())
            muted = bool(self._endpoint.GetMute())
            level = max(0, min(100, int(round(scalar * 100))))
            return VolumeData(
                available=True,
                level=level,
                muted=muted,
                device_name=self._device_name,
                status_text="Muted" if muted else f"{level}%",
            )
        except Exception:
            return VolumeData(available=False, status_text="Audio Unavailable")

    def set_volume(self, level: int) -> bool:
        if not self._available or self._endpoint is None:
            return False
        try:
            clamped = max(0, min(100, int(level)))
            self._endpoint.SetMasterVolumeLevelScalar(clamped / 100.0, None)
            return True
        except Exception:
            return False

    def toggle_mute(self) -> bool:
        if not self._available or self._endpoint is None:
            return False
        try:
            current = bool(self._endpoint.GetMute())
            self._endpoint.SetMute(0 if current else 1, None)
            return True
        except Exception:
            return False


class SystemMonitorService:
    """Runs lightweight background monitoring off the Qt UI thread."""

    def __init__(self, event_bus: IslandEventBus, settings: AppSettings) -> None:
        self._bus = event_bus
        self._settings = settings
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._own_hwnd: int = 0
        self._volume_ctrl: WindowsVolumeController | None = None
        self._volume_lock = threading.Lock()

        # Last emitted snapshots for diffing (avoid redundant UI repaints)
        self._last_battery: BatteryData | None = None
        self._last_volume: VolumeData | None = None
        self._last_mic: MicData | None = None
        self._last_camera: CameraData | None = None
        self._last_net: NetworkData | None = None
        self._last_fullscreen: bool | None = None
        self._last_app: AppActivityData | None = None

    def set_own_hwnd(self, hwnd: int) -> None:
        self._own_hwnd = int(hwnd)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="DynamicIsland-SystemMonitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def set_volume(self, level: int) -> None:
        """Adjust system volume from UI slider without blocking UI thread."""
        def _worker() -> None:
            with self._volume_lock:
                if self._volume_ctrl is not None and self._volume_ctrl.set_volume(level):
                    vol = self._volume_ctrl.read()
                    self._last_volume = vol
                    self._bus.volume_updated.emit(vol)

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_mute(self) -> None:
        """Toggle Windows master mute from UI button."""
        def _worker() -> None:
            with self._volume_lock:
                if self._volume_ctrl is not None and self._volume_ctrl.toggle_mute():
                    vol = self._volume_ctrl.read()
                    self._last_volume = vol
                    self._bus.volume_updated.emit(vol)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_loop(self) -> None:
        with self._volume_lock:
            self._volume_ctrl = WindowsVolumeController()

        last_sys_t = 0.0
        last_mic_t = 0.0
        last_fs_t = 0.0

        while not self._stop_event.is_set():
            now = time.monotonic()

            if (now - last_sys_t) * 1000.0 >= self._settings.system_poll_interval_ms:
                last_sys_t = now
                batt = read_battery_status()
                if batt != self._last_battery:
                    self._last_battery = batt
                    self._bus.battery_updated.emit(batt)

                with self._volume_lock:
                    vol = self._volume_ctrl.read() if self._volume_ctrl else VolumeData()
                if vol != self._last_volume:
                    self._last_volume = vol
                    self._bus.volume_updated.emit(vol)

            if (now - last_mic_t) * 1000.0 >= self._settings.mic_poll_interval_ms:
                last_mic_t = now
                mic = read_active_microphone_apps()
                if mic != self._last_mic:
                    self._last_mic = mic
                    self._bus.mic_updated.emit(mic)

                cam = read_active_webcam_apps()
                if cam != self._last_camera:
                    self._last_camera = cam
                    self._bus.camera_updated.emit(cam)

                # Live download velocity pulse
                try:
                    import psutil
                    net = psutil.net_io_counters()
                    if hasattr(self, "_last_net_bytes") and self._last_net_bytes > 0:
                        dt = now - getattr(self, "_last_net_time", now)
                        if dt > 0.4:
                            diff = max(0, net.bytes_recv - self._last_net_bytes)
                            speed_mb = diff / dt / (1024 * 1024)
                            is_dl = speed_mb >= 0.8  # Threshold > 800 KB/s
                            speed_str = (
                                f"{speed_mb:.1f} MB/s"
                                if speed_mb >= 1.0
                                else f"{int(speed_mb * 1024)} KB/s"
                            )
                            net_data = NetworkData(
                                is_downloading=is_dl,
                                speed_mbps=speed_mb,
                                speed_str=speed_str,
                                total_received_mb=net.bytes_recv / (1024 * 1024),
                            )
                            if is_dl or (self._last_net and self._last_net.is_downloading):
                                self._last_net = net_data
                                self._bus.network_updated.emit(net_data)
                    self._last_net_bytes = net.bytes_recv
                    self._last_net_time = now
                except Exception:
                    pass

            if (now - last_fs_t) * 1000.0 >= self._settings.fullscreen_poll_interval_ms:
                last_fs_t = now
                fs = is_fullscreen_app_active(self._own_hwnd)
                if fs != self._last_fullscreen:
                    self._last_fullscreen = fs
                    self._bus.fullscreen_changed.emit(fs)

                proc_name, title = get_foreground_app_info(self._own_hwnd)
                app_data = AppActivityData(app_name=proc_name, window_title=title, is_fullscreen=fs)
                if app_data != self._last_app:
                    self._last_app = app_data
                    self._bus.app_activity_updated.emit(app_data)

            self._stop_event.wait(0.35)
