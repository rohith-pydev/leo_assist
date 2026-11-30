"""Coordinated Qt Property Animation engine for Dynamic Island morphing."""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation,
    QObject,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRect,
    QSize,
    Signal,
)

from .curves import (
    create_collapse_easing_curve,
    create_opacity_easing_curve,
    create_spring_easing_curve,
)


class IslandAnimator(QObject):
    """Drives synchronized, interruptible 60 FPS morph animations.

    Animates pill geometry (always anchored to top-center of the target monitor),
    corner radius, glow intensity, and content opacity in parallel without
    causing jumps or flicker when interrupted mid-flight.
    """

    morph_finished = Signal()

    def __init__(self, target_widget: QObject, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._target = target_widget
        self._active_group: QParallelAnimationGroup | None = None
        self._content_fade_anim: QPropertyAnimation | None = None

    def stop_all(self) -> None:
        """Safely halt any running animation group."""
        if self._active_group is not None:
            if self._active_group.state() == QAbstractAnimation.State.Running:
                self._active_group.stop()
            self._active_group.deleteLater()
            self._active_group = None
        if self._content_fade_anim is not None:
            if self._content_fade_anim.state() == QAbstractAnimation.State.Running:
                self._content_fade_anim.stop()
            self._content_fade_anim.deleteLater()
            self._content_fade_anim = None

    def morph_to(
        self,
        target_rect: QRect,
        target_radius: float,
        target_glow: float,
        expanding: bool = True,
        duration_ms: int | None = None,
    ) -> None:
        """Smoothly morph the island widget from its current live properties."""
        if self._active_group is not None:
            if self._active_group.state() == QAbstractAnimation.State.Running:
                self._active_group.stop()
            self._active_group.deleteLater()

        duration = duration_ms if duration_ms is not None else (420 if expanding else 300)
        easing = create_spring_easing_curve() if expanding else create_collapse_easing_curve()

        group = QParallelAnimationGroup(self)

        # 1. Geometry morph (interpolates from live mid-flight geometry)
        geom_anim = QPropertyAnimation(self._target, b"geometry", group)
        geom_anim.setDuration(duration)
        geom_anim.setStartValue(self._target.geometry())
        geom_anim.setEndValue(target_rect)
        geom_anim.setEasingCurve(easing)
        group.addAnimation(geom_anim)

        # 2. Corner radius morph (pill capsule <-> rounded glass panel)
        radius_anim = QPropertyAnimation(self._target, b"cornerRadius", group)
        radius_anim.setDuration(duration)
        radius_anim.setStartValue(float(self._target.property("cornerRadius") or 22.0))
        radius_anim.setEndValue(float(target_radius))
        radius_anim.setEasingCurve(easing)
        group.addAnimation(radius_anim)

        # 3. Ambient glow intensity transition
        glow_anim = QPropertyAnimation(self._target, b"glowIntensity", group)
        glow_anim.setDuration(max(220, duration - 40))
        glow_anim.setStartValue(float(self._target.property("glowIntensity") or 0.25))
        glow_anim.setEndValue(float(target_glow))
        glow_anim.setEasingCurve(create_opacity_easing_curve())
        group.addAnimation(glow_anim)

        group.finished.connect(self.morph_finished.emit)
        self._active_group = group
        group.start()

    def animate_content_opacity(
        self,
        opacity_effect: QObject,
        start_val: float,
        end_val: float,
        duration_ms: int = 210,
    ) -> None:
        """Fade inner content cleanly without affecting outer glass frame."""
        if self._content_fade_anim is not None:
            if self._content_fade_anim.state() == QAbstractAnimation.State.Running:
                self._content_fade_anim.stop()
            self._content_fade_anim.deleteLater()

        anim = QPropertyAnimation(opacity_effect, b"opacity", self)
        anim.setDuration(duration_ms)
        anim.setStartValue(float(start_val))
        anim.setEndValue(float(end_val))
        anim.setEasingCurve(create_opacity_easing_curve())
        self._content_fade_anim = anim
        anim.start()

    @staticmethod
    def centered_top_rect(
        screen_geometry: QRect,
        size: QSize,
        top_margin: int,
        shadow_pad: int = 16,
    ) -> QRect:
        """Calculate top-center window rect including outer soft-shadow padding."""
        total_w = size.width() + shadow_pad * 2
        total_h = size.height() + shadow_pad * 2
        x = screen_geometry.x() + (screen_geometry.width() - total_w) // 2
        y = screen_geometry.y() + top_margin - shadow_pad
        return QRect(x, y, total_w, total_h)
