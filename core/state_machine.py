"""Dynamic Island 5-state finite state machine."""

from __future__ import annotations

from enum import Enum
from typing import Callable


class IslandState(str, Enum):
    """Core visual and interaction states of the Dynamic Island."""

    COMPACT = "compact"
    HOVER = "hover"
    EXPANDED = "expanded"
    NOTIFICATION = "notification"
    CALL = "call"
    CHARGING = "charging"
    INTERACTIVE = "interactive"


class IslandStateMachine:
    """Manages deterministic transitions between Dynamic Island states.

    Kept UI-framework agnostic so it can be unit-tested cleanly without Qt
    and wired into Qt signals by the main window.
    """

    def __init__(
        self,
        on_transition: Callable[[IslandState, IslandState], None] | None = None,
    ) -> None:
        self._state: IslandState = IslandState.COMPACT
        self._previous_state: IslandState = IslandState.COMPACT
        self._on_transition = on_transition
        self._pointer_inside: bool = False
        self._pinned_interactive: bool = False

    @property
    def state(self) -> IslandState:
        return self._state

    @property
    def previous_state(self) -> IslandState:
        return self._previous_state

    @property
    def pointer_inside(self) -> bool:
        return self._pointer_inside

    def set_transition_callback(
        self, callback: Callable[[IslandState, IslandState], None]
    ) -> None:
        self._on_transition = callback

    def _transition(self, target: IslandState) -> bool:
        if target == self._state:
            return False
        old = self._state
        self._previous_state = old
        self._state = target
        if self._on_transition is not None:
            self._on_transition(old, target)
        return True

    def on_pointer_enter(self) -> bool:
        """Handle mouse cursor entering the Dynamic Island."""
        self._pointer_inside = True
        if self._state == IslandState.COMPACT:
            return self._transition(IslandState.HOVER)
        return False

    def on_pointer_leave(self) -> bool:
        """Handle mouse cursor leaving the Dynamic Island."""
        self._pointer_inside = False
        if self._state == IslandState.HOVER:
            return self._transition(IslandState.COMPACT)
        return False

    def on_click_toggle(self) -> bool:
        """Expand from compact/hover/notification, or collapse if expanded."""
        if self._state in (
            IslandState.COMPACT,
            IslandState.HOVER,
            IslandState.NOTIFICATION,
        ):
            return self._transition(IslandState.EXPANDED)
        if self._state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            self._pinned_interactive = False
            target = IslandState.HOVER if self._pointer_inside else IslandState.COMPACT
            return self._transition(target)
        return False

    def enter_interactive(self) -> bool:
        """Promote expanded panel into active interactive control mode."""
        self._pinned_interactive = True
        return self._transition(IslandState.INTERACTIVE)

    def show_notification(self, force: bool = False) -> bool:
        """Enter notification state unless user is actively interacting."""
        if not force and self._state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            return False
        return self._transition(IslandState.NOTIFICATION)

    def dismiss_notification(self) -> bool:
        """Return from notification state to hover or compact."""
        if self._state != IslandState.NOTIFICATION:
            return False
        target = IslandState.HOVER if self._pointer_inside else IslandState.COMPACT
        return self._transition(target)

    def show_call(self) -> bool:
        """Enter incoming call state."""
        return self._transition(IslandState.CALL)

    def dismiss_call(self) -> bool:
        """Dismiss call and return to hover or compact."""
        if self._state != IslandState.CALL:
            return False
        target = IslandState.HOVER if self._pointer_inside else IslandState.COMPACT
        return self._transition(target)

    def show_charging(self) -> bool:
        """Enter charging animation HUD state."""
        return self._transition(IslandState.CHARGING)

    def dismiss_charging(self) -> bool:
        """Dismiss charging HUD and return to hover or compact."""
        if self._state != IslandState.CHARGING:
            return False
        target = IslandState.HOVER if self._pointer_inside else IslandState.COMPACT
        return self._transition(target)

    def collapse(self) -> bool:
        """Force collapse back to compact state (e.g., Escape key or blur)."""
        self._pinned_interactive = False
        return self._transition(IslandState.COMPACT)

    def expand(self) -> bool:
        """Explicitly open expanded panel."""
        return self._transition(IslandState.EXPANDED)
