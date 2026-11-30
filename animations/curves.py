"""Tuned spring and cubic-bezier easing curves for 60 FPS Dynamic Island motion."""

from __future__ import annotations

import math
from PySide6.QtCore import QEasingCurve


def spring_easing_value(
    progress: float,
    damping: float = 11.5,
    angular_freq: float = 14.0,
) -> float:
    """Critically/lightly under-damped spring curve normalized to [0, 1]."""
    t = max(0.0, min(1.0, float(progress)))
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    raw = 1.0 - math.exp(-damping * t) * (
        math.cos(angular_freq * t) + (damping / angular_freq) * math.sin(angular_freq * t)
    )
    end_val = 1.0 - math.exp(-damping) * (
        math.cos(angular_freq) + (damping / angular_freq) * math.sin(angular_freq)
    )
    return raw / end_val if end_val != 0 else t


def smooth_cubic_out(progress: float) -> float:
    """Smooth deceleration curve for collapses and opacity fades."""
    t = max(0.0, min(1.0, float(progress)))
    inv = 1.0 - t
    return 1.0 - inv * inv * inv


def create_spring_easing_curve() -> QEasingCurve:
    """Return a tuned PySide6 QEasingCurve with organic iOS-style overshoot.

    Uses native Qt OutBack with calibrated 1.15 overshoot to avoid C++ callback
    marshaling issues with QEasingCurve.Type.Custom in Qt6/PySide6.
    """
    curve = QEasingCurve(QEasingCurve.Type.OutBack)
    curve.setOvershoot(1.15)
    return curve


def create_collapse_easing_curve() -> QEasingCurve:
    """Return a PySide6 QEasingCurve tuned for crisp, zero-bounce collapse."""
    return QEasingCurve(QEasingCurve.Type.OutCubic)


def create_opacity_easing_curve() -> QEasingCurve:
    """Return a PySide6 QEasingCurve for smooth content cross-fades."""
    return QEasingCurve(QEasingCurve.Type.InOutCubic)
