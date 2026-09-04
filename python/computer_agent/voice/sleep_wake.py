from __future__ import annotations

import logging
import threading
from typing import Callable

logger = logging.getLogger("computer_agent.sleep_wake")

try:
    import AppKit
    HAS_APPKIT = True
except Exception:  # pragma: no cover
    AppKit = None
    HAS_APPKIT = False


class SleepWakeObserver:
    """Monitors macOS system sleep/wake notifications (NSWorkspaceDidWakeNotification)

    to ensure CoreAudio streams and voice processing pipelines are resilient to lid opening and display wake.
    """

    def __init__(self, on_wake_callback: Callable[[], None] | None = None) -> None:
        self.on_wake_callback = on_wake_callback
        self._observer_token = None
        self._screens_observer_token = None
        self._is_active = False
        self._lock = threading.Lock()
        self.wake_events_count = 0

    def start(self) -> bool:
        """Subscribes to macOS NSWorkspace wake notifications."""
        with self._lock:
            if self._is_active:
                return True

            if HAS_APPKIT and hasattr(AppKit, "NSWorkspace"):
                try:
                    center = AppKit.NSWorkspace.sharedWorkspace().notificationCenter()
                    # Callback wrapper
                    def _handle_wake_notification(notification: object) -> None:
                        logger.info("Received macOS system wake notification")
                        self.handle_wake()

                    if hasattr(AppKit, "NSWorkspaceDidWakeNotification"):
                        self._observer_token = center.addObserverForName_object_queue_usingBlock_(
                            AppKit.NSWorkspaceDidWakeNotification,
                            None,
                            None,
                            _handle_wake_notification,
                        )
                    if hasattr(AppKit, "NSWorkspaceScreensDidWakeNotification"):
                        self._screens_observer_token = center.addObserverForName_object_queue_usingBlock_(
                            AppKit.NSWorkspaceScreensDidWakeNotification,
                            None,
                            None,
                            _handle_wake_notification,
                        )
                    self._is_active = True
                    logger.info("SleepWakeObserver registered with NSWorkspace notification center")
                    return True
                except Exception as exc:
                    logger.warning("Could not register NSWorkspace notification observer: %s", exc)

            self._is_active = True
            return True

    def stop(self) -> None:
        """Unsubscribes from NSWorkspace notifications."""
        with self._lock:
            if not self._is_active:
                return

            if HAS_APPKIT and hasattr(AppKit, "NSWorkspace"):
                try:
                    center = AppKit.NSWorkspace.sharedWorkspace().notificationCenter()
                    if self._observer_token:
                        center.removeObserver_(self._observer_token)
                        self._observer_token = None
                    if self._screens_observer_token:
                        center.removeObserver_(self._screens_observer_token)
                        self._screens_observer_token = None
                except Exception as exc:
                    logger.warning("Error removing NSWorkspace observer: %s", exc)

            self._is_active = False

    def handle_wake(self) -> None:
        """Executes recovery callback to re-initialize audio input and VAD state."""
        self.wake_events_count += 1
        logger.info("System wake event #%d triggered resilience recovery", self.wake_events_count)
        if self.on_wake_callback:
            try:
                self.on_wake_callback()
            except Exception as exc:
                logger.error("Error during sleep/wake recovery callback: %s", exc)

    def trigger_wake_for_testing(self) -> None:
        """Simulates a system wake event for automated testing."""
        self.handle_wake()

    @property
    def is_active(self) -> bool:
        return self._is_active
