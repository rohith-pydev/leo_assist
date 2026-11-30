"""Abstract base contract for pluggable Dynamic Island modules."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QWidget


class IslandModule(QFrame):
    """Base widget class for expanded/modular cards inside the Dynamic Island."""

    module_id: str = "base"
    display_name: str = "Module"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GlassCard")

    def cleanup(self) -> None:
        """Stop any internal timers or resources on shutdown."""
        return None
