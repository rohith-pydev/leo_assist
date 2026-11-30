"""60 FPS horizontal spring-slide + fade stacked widget for Live Activity cards."""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    Signal,
)
from PySide6.QtWidgets import QStackedWidget, QWidget

from animations.curves import create_spring_easing_curve


class SlidingStackedWidget(QStackedWidget):
    """Smoothly slides between Live Activity cards using tuned spring physics."""

    slide_started = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._anim_group: QParallelAnimationGroup | None = None
        self._next_idx: int = 0

    def slide_to_index(self, index: int, duration_ms: int = 420) -> None:
        """Animate a horizontal slide transition to the target card index."""
        count = self.count()
        if count == 0:
            return
        target = index % count
        current = self.currentIndex()
        if target == current:
            return

        if self._anim_group is not None:
            if self._anim_group.state() == QAbstractAnimation.State.Running:
                self._anim_group.stop()
                self._finalize_slide()

        w = max(1, self.width())
        direction = 1 if target > current else -1
        # Wrap-around feels natural when stepping from last -> first
        if current == count - 1 and target == 0:
            direction = 1
        elif current == 0 and target == count - 1:
            direction = -1

        curr_widget = self.widget(current)
        next_widget = self.widget(target)
        if curr_widget is None or next_widget is None:
            self.setCurrentIndex(target)
            return

        self._next_idx = target
        next_widget.setGeometry(0, 0, self.width(), self.height())
        next_widget.move(direction * w, 0)
        next_widget.show()
        next_widget.raise_()

        easing = create_spring_easing_curve()
        group = QParallelAnimationGroup(self)

        anim_curr = QPropertyAnimation(curr_widget, b"pos", group)
        anim_curr.setDuration(duration_ms)
        anim_curr.setStartValue(QPoint(0, 0))
        anim_curr.setEndValue(QPoint(-direction * w, 0))
        anim_curr.setEasingCurve(easing)

        anim_next = QPropertyAnimation(next_widget, b"pos", group)
        anim_next.setDuration(duration_ms)
        anim_next.setStartValue(QPoint(direction * w, 0))
        anim_next.setEndValue(QPoint(0, 0))
        anim_next.setEasingCurve(easing)

        group.addAnimation(anim_curr)
        group.addAnimation(anim_next)
        group.finished.connect(self._finalize_slide)

        self._anim_group = group
        self.slide_started.emit(target)
        group.start()

    def _finalize_slide(self) -> None:
        curr = self.currentWidget()
        if curr is not None:
            curr.move(0, 0)
        self.setCurrentIndex(self._next_idx)
        active = self.currentWidget()
        if active is not None:
            active.move(0, 0)
        if self._anim_group is not None:
            self._anim_group.deleteLater()
            self._anim_group = None
