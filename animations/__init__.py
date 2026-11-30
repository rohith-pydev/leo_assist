"""Reusable animation engine for Apple-inspired fluid glass morphing."""

from .curves import (
    create_collapse_easing_curve,
    create_opacity_easing_curve,
    create_spring_easing_curve,
    smooth_cubic_out,
    spring_easing_value,
)

__all__ = [
    "create_collapse_easing_curve",
    "create_opacity_easing_curve",
    "create_spring_easing_curve",
    "smooth_cubic_out",
    "spring_easing_value",
]

try:
    from .animator import IslandAnimator

    __all__.append("IslandAnimator")
except ImportError:  # pragma: no cover - headless test environments without PySide6
    pass
