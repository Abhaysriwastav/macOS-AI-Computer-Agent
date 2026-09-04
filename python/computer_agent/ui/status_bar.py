from __future__ import annotations

import logging
import threading
from typing import Callable

logger = logging.getLogger("computer_agent.status_bar")

try:
    import AppKit
    import objc
    HAS_APPKIT = True
except Exception:  # pragma: no cover
    AppKit = None
    objc = None
    HAS_APPKIT = False


class StatusBarApp:
    """macOS Status Bar Menu Item with live visual indicators:

    - 🟢 Listening: Continuous voice listening active in background
    - 🟡 Processing: Transcribing or executing tool actions
    - ⚪ Idle: Background daemon paused / standby
    """

    STATE_ICONS = {
        "listening": "🟢 Listening",
        "processing": "🟡 Processing",
        "idle": "⚪ Idle",
    }

    def __init__(
        self,
        on_toggle_daemon: Callable[[bool], None] | None = None,
        headless: bool = False,
    ) -> None:
        self.on_toggle_daemon = on_toggle_daemon
        self.headless = headless or not HAS_APPKIT
        self.current_state = "idle"
        self.daemon_active = False
        self._status_item = None
        self._menu = None
        self._toggle_item = None
        self._status_label_item = None
        self._app = None

    def set_state(self, state: str) -> None:
        """Updates the visual indicator in the status bar."""
        normalized = state.lower().strip()
        if normalized not in self.STATE_ICONS:
            normalized = "idle"
        self.current_state = normalized
        indicator = self.STATE_ICONS[normalized]

        if not self.headless and self._status_item:
            try:
                button = self._status_item.button()
                if button:
                    button.setTitle_(indicator)
                if self._status_label_item:
                    self._status_label_item.setTitle_(f"Status: {indicator}")
            except Exception as exc:
                logger.debug("Could not update status item title: %s", exc)

        logger.info("Status bar state changed to: %s", indicator)

    def toggle_daemon(self) -> bool:
        """Toggles the continuous background listening daemon on or off."""
        self.daemon_active = not self.daemon_active
        if self.daemon_active:
            self.set_state("listening")
            toggle_title = "Pause Listening Daemon"
        else:
            self.set_state("idle")
            toggle_title = "Start Listening Daemon"

        if not self.headless and self._toggle_item:
            try:
                self._toggle_item.setTitle_(toggle_title)
            except Exception:
                pass

        if self.on_toggle_daemon:
            try:
                self.on_toggle_daemon(self.daemon_active)
            except Exception as exc:
                logger.error("Error in on_toggle_daemon callback: %s", exc)

        return self.daemon_active

    def setup_status_bar(self) -> bool:
        """Configures the native NSStatusBar item and menu items."""
        if self.headless:
            return True

        try:
            self._app = AppKit.NSApplication.sharedApplication()
            # Set activation policy to accessory so it doesn't show in Dock
            self._app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)

            status_bar = AppKit.NSStatusBar.systemStatusBar()
            # NSVariableStatusItemLength = -1
            self._status_item = status_bar.statusItemWithLength_(-1)
            button = self._status_item.button()
            if button:
                button.setTitle_(self.STATE_ICONS[self.current_state])

            self._menu = AppKit.NSMenu.alloc().init()

            # Header status item
            self._status_label_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                f"Status: {self.STATE_ICONS[self.current_state]}",
                None,
                "",
            )
            self._status_label_item.setEnabled_(False)
            self._menu.addItem_(self._status_label_item)
            self._menu.addItem_(AppKit.NSMenuItem.separatorItem())

            # Toggle daemon item
            class MenuTarget(AppKit.NSObject):
                app_ref = None

                def toggleAction_(self, sender):
                    if self.app_ref:
                        self.app_ref.toggle_daemon()

                def healthcheckAction_(self, sender):
                    import subprocess
                    subprocess.Popen(["python3", "-m", "computer_agent", "healthcheck"])

                def settingsAction_(self, sender):
                    import subprocess
                    subprocess.Popen(["open", "x-apple.systempreferences:"])

                def quitAction_(self, sender):
                    if self.app_ref:
                        self.app_ref.quit()

            self._target = MenuTarget.alloc().init()
            self._target.app_ref = self

            self._toggle_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Start Listening Daemon",
                objc.selector(self._target.toggleAction_, signature=b"v@:@"),
                "",
            )
            self._toggle_item.setTarget_(self._target)
            self._menu.addItem_(self._toggle_item)

            # Healthcheck item
            health_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Run Healthcheck",
                objc.selector(self._target.healthcheckAction_, signature=b"v@:@"),
                "",
            )
            health_item.setTarget_(self._target)
            self._menu.addItem_(health_item)

            # Open System Settings
            settings_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Open System Settings",
                objc.selector(self._target.settingsAction_, signature=b"v@:@"),
                "",
            )
            settings_item.setTarget_(self._target)
            self._menu.addItem_(settings_item)

            self._menu.addItem_(AppKit.NSMenuItem.separatorItem())

            # Quit item
            quit_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Quit Computer Agent",
                objc.selector(self._target.quitAction_, signature=b"v@:@"),
                "q",
            )
            quit_item.setTarget_(self._target)
            self._menu.addItem_(quit_item)

            self._status_item.setMenu_(self._menu)
            logger.info("macOS status bar item successfully configured")
            return True
        except Exception as exc:
            logger.warning("Could not setup native status bar: %s. Falling back to headless mode.", exc)
            self.headless = True
            return False

    def run(self) -> None:
        """Starts the native macOS status bar menu application event loop."""
        self.setup_status_bar()
        if not self.headless and self._app:
            self._app.run()

    def quit(self) -> None:
        """Terminates the status bar application."""
        if self.daemon_active:
            self.toggle_daemon()
        if not self.headless and self._app:
            try:
                self._app.terminate_(None)
            except Exception:
                pass
