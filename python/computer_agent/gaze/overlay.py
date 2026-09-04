from __future__ import annotations

import multiprocessing as mp
import time
from typing import Any

try:
    import tkinter as tk
except ImportError:
    tk = None


def _run_overlay_process(
    pipe_conn: Any,
    dot_radius: int,
    dot_color: str,
    alpha: float,
) -> None:
    """Runs the Tkinter overlay window on the main thread of a separate process."""
    if tk is None:
        return
    try:
        root = tk.Tk()
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()

        root.geometry(f"{screen_w}x{screen_h}+0+0")
        root.overrideredirect(True)
        root.attributes("-topmost", True)

        try:
            root.attributes("-alpha", alpha)
            root.config(bg="systemTransparent")
            canvas = tk.Canvas(root, bg="systemTransparent", highlightthickness=0)
        except Exception:
            root.attributes("-alpha", 0.75)
            canvas = tk.Canvas(root, bg="black", highlightthickness=0)
            try:
                root.wm_attributes("-transparentcolor", "black")
            except Exception:
                pass

        canvas.pack(fill="both", expand=True)

        cx, cy = screen_w // 2, screen_h // 2
        r = dot_radius
        ring = canvas.create_oval(cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4, outline=dot_color, width=2)
        dot = canvas.create_oval(cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2, fill=dot_color, outline="")

        def _poll_pipe() -> None:
            try:
                while pipe_conn.poll():
                    msg = pipe_conn.recv()
                    if msg == "stop":
                        root.destroy()
                        return
                    if isinstance(msg, (tuple, list)) and len(msg) >= 2:
                        x, y = int(msg[0]), int(msg[1])
                        canvas.coords(ring, x - r - 4, y - r - 4, x + r + 4, y + r + 4)
                        canvas.coords(dot, x - r // 2, y - r // 2, x + r // 2, y + r // 2)
            except Exception:
                pass
            root.after(16, _poll_pipe)

        root.after(16, _poll_pipe)
        root.mainloop()
    except Exception:
        pass


class GazeOverlay:
    """Non-intrusive translucent visual dot overlay on top of macOS screen."""

    def __init__(
        self,
        dot_radius: int = 22,
        dot_color: str = "#00E5FF",
        alpha: float = 0.75,
    ) -> None:
        self.dot_radius = dot_radius
        self.dot_color = dot_color
        self.alpha = alpha

        self._parent_conn: Any = None
        self._child_conn: Any = None
        self._process: mp.Process | None = None
        self._running: bool = False

    def start(self) -> bool:
        if tk is None:
            return False
        if self._running and self._process and self._process.is_alive():
            return True

        try:
            self._parent_conn, self._child_conn = mp.Pipe()
            ctx = mp.get_context("spawn")
            self._process = ctx.Process(
                target=_run_overlay_process,
                args=(self._child_conn, self.dot_radius, self.dot_color, self.alpha),
                daemon=True,
            )
            self._process.start()
            self._running = True
            time.sleep(0.2)
            return True
        except Exception:
            self._running = False
            return False

    def stop(self) -> None:
        self._running = False
        if self._parent_conn:
            try:
                self._parent_conn.send("stop")
            except Exception:
                pass
        if self._process and self._process.is_alive():
            try:
                self._process.join(timeout=0.5)
                if self._process.is_alive():
                    self._process.terminate()
            except Exception:
                pass
        self._process = None
        self._parent_conn = None
        self._child_conn = None

    def update_position(self, pixel_x: int, pixel_y: int) -> None:
        """Sends new gaze coordinates to the overlay renderer."""
        if not self._running or self._parent_conn is None:
            return
        try:
            self._parent_conn.send((pixel_x, pixel_y))
        except Exception:
            pass
