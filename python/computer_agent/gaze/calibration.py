from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np

try:
    import tkinter as tk
except ImportError:
    tk = None


CALIBRATION_FILE_DEFAULT = os.path.expanduser("~/.computer_agent/gaze_calibration.json")

# 13-Point Comprehensive Calibration Grid
THIRTEEN_POINT_GRID: list[tuple[float, float]] = [
    (0.08, 0.08),  # 1. Top-Left Inset
    (0.50, 0.08),  # 2. Top-Center
    (0.92, 0.08),  # 3. Top-Right Inset
    (0.25, 0.28),  # 4. Upper-Quarter-Left
    (0.75, 0.28),  # 5. Upper-Quarter-Right
    (0.08, 0.50),  # 6. Middle-Left
    (0.50, 0.50),  # 7. Center
    (0.92, 0.50),  # 8. Middle-Right
    (0.25, 0.72),  # 9. Lower-Quarter-Left
    (0.75, 0.72),  # 10. Lower-Quarter-Right
    (0.08, 0.92),  # 11. Bottom-Left Inset
    (0.50, 0.92),  # 12. Bottom-Center
    (0.92, 0.92),  # 13. Bottom-Right Inset
]


@dataclass
class GazeCalibration:
    """Per-User 13-point polynomial Ridge regression calibration mapping geometric gaze & head pose to display pixels."""

    screen_width: int = 1920
    screen_height: int = 1080
    # Ridge regression weights for X and Y: [c0, c_u, c_v, c_uv, c_u2, c_v2, c_yaw, c_pitch]
    coeff_x: list[float] = field(default_factory=lambda: [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    coeff_y: list[float] = field(default_factory=lambda: [0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    rmse_px: float = 0.0
    rmse_deg: float = 0.0
    is_calibrated: bool = False
    calibration_date: str = ""
    auto_load: bool = True

    def __post_init__(self) -> None:
        if self.auto_load and not self.is_calibrated:
            self.load()

    def _build_features(self, u: float, v: float, yaw: float = 0.0, pitch: float = 0.0) -> np.ndarray:
        """Constructs 2nd-order polynomial and head pose feature vector."""
        return np.array([1.0, u, v, u * v, u**2, v**2, yaw * 0.01, pitch * 0.01], dtype=np.float64)

    def calibrate(
        self,
        point_pairs: Sequence[tuple[tuple[float, float] | tuple[float, float, float, float], tuple[float, float]]],
        alpha: float = 0.001,
    ) -> bool:

        """Fits 2nd-order polynomial Ridge regression model from calibration points.

        Each pair is ((u, v, [yaw, pitch]), (target_x, target_y)).
        """
        if len(point_pairs) < 4:
            return False

        features_list: list[np.ndarray] = []
        targets_x: list[float] = []
        targets_y: list[float] = []

        for p_in, p_tgt in point_pairs:
            u = p_in[0]
            v = p_in[1]
            yaw = p_in[2] if len(p_in) > 2 else 0.0
            pitch = p_in[3] if len(p_in) > 3 else 0.0

            features_list.append(self._build_features(u, v, yaw, pitch))
            targets_x.append(p_tgt[0])
            targets_y.append(p_tgt[1])

        X = np.array(features_list, dtype=np.float64)
        Y_x = np.array(targets_x, dtype=np.float64)
        Y_y = np.array(targets_y, dtype=np.float64)

        n_features = X.shape[1]
        I_reg = np.eye(n_features, dtype=np.float64) * alpha
        # Do not regularize the bias intercept term
        I_reg[0, 0] = 0.0

        try:
            # Ridge regression closed form: W = (X^T X + alpha * I)^(-1) X^T Y
            XtX = X.T @ X + I_reg
            W_x = np.linalg.solve(XtX, X.T @ Y_x)
            W_y = np.linalg.solve(XtX, X.T @ Y_y)

            self.coeff_x = [float(w) for w in W_x]
            self.coeff_y = [float(w) for w in W_y]

            # Compute calibration Root Mean Square Error (RMSE)
            pred_x = X @ W_x
            pred_y = X @ W_y
            err_x_px = (pred_x - Y_x) * self.screen_width
            err_y_px = (pred_y - Y_y) * self.screen_height
            sq_err = err_x_px**2 + err_y_px**2
            self.rmse_px = float(np.sqrt(np.mean(sq_err)))
            # Approximate angular error: 1 degree ~ 35px at 550mm viewing distance
            self.rmse_deg = self.rmse_px / 35.0

            self.is_calibrated = True
            self.calibration_date = time.strftime("%Y-%m-%d %H:%M:%S")
            self.save()
            return True
        except Exception:
            return False

    def map_to_screen(
        self,
        raw_point: tuple[float, float],
        yaw: float = 0.0,
        pitch: float = 0.0,
    ) -> tuple[float, float]:
        """Maps normalized (0.0 to 1.0) gaze & pose to normalized screen coordinate (0.0 to 1.0)."""
        u, v = raw_point
        feat = self._build_features(u, v, yaw, pitch)

        if len(self.coeff_x) == len(feat) and len(self.coeff_y) == len(feat):
            mapped_x = float(feat @ np.array(self.coeff_x))
            mapped_y = float(feat @ np.array(self.coeff_y))
        elif len(self.coeff_x) >= 6 and len(self.coeff_y) >= 6:
            # Compatibility with 6-feature legacy models
            sub_feat = feat[:6]
            mapped_x = float(sub_feat @ np.array(self.coeff_x[:6]))
            mapped_y = float(sub_feat @ np.array(self.coeff_y[:6]))
        else:
            mapped_x = u
            mapped_y = v

        return (max(0.0, min(1.0, mapped_x)), max(0.0, min(1.0, mapped_y)))

    def map_to_pixels(
        self,
        raw_point: tuple[float, float],
        yaw: float = 0.0,
        pitch: float = 0.0,
    ) -> tuple[int, int]:
        """Maps normalized camera point to integer pixel coordinates."""
        nx, ny = self.map_to_screen(raw_point, yaw=yaw, pitch=pitch)
        return (int(round(nx * self.screen_width)), int(round(ny * self.screen_height)))

    def save(self, filepath: str = CALIBRATION_FILE_DEFAULT) -> bool:
        """Persists calibration coefficients to disk."""
        try:
            path = Path(filepath)
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "screen_width": self.screen_width,
                "screen_height": self.screen_height,
                "coeff_x": self.coeff_x,
                "coeff_y": self.coeff_y,
                "rmse_px": self.rmse_px,
                "rmse_deg": self.rmse_deg,
                "is_calibrated": self.is_calibrated,
                "calibration_date": self.calibration_date,
            }
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            return True
        except Exception:
            return False

    def load(self, filepath: str = CALIBRATION_FILE_DEFAULT) -> bool:
        """Loads calibration coefficients from disk if available."""
        try:
            path = Path(filepath)
            if not path.is_file():
                return False
            data = json.loads(path.read_text(encoding="utf-8"))
            self.screen_width = data.get("screen_width", self.screen_width)
            self.screen_height = data.get("screen_height", self.screen_height)
            self.coeff_x = data.get("coeff_x", self.coeff_x)
            self.coeff_y = data.get("coeff_y", self.coeff_y)
            self.rmse_px = data.get("rmse_px", 0.0)
            self.rmse_deg = data.get("rmse_deg", 0.0)
            self.is_calibrated = data.get("is_calibrated", False)
            self.calibration_date = data.get("calibration_date", "")
            return True
        except Exception:
            return False


def run_startup_calibration(
    tracker: Any,
    calibration: GazeCalibration,
    target_points: list[tuple[float, float]] | None = None,
    samples_per_point: int = 18,
) -> bool:
    """Runs an interactive 13-point screen calibration sequence with blink filtering and head pose check."""
    if tk is None:
        print("Tkinter not available for GUI calibration.")
        return False

    grid = target_points or THIRTEEN_POINT_GRID
    collected_pairs: list[tuple[tuple[float, float, float, float], tuple[float, float]]] = []

    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.config(bg="#121212")

    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    calibration.screen_width = screen_w
    calibration.screen_height = screen_h

    canvas = tk.Canvas(root, bg="#121212", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    header_text = canvas.create_text(
        screen_w // 2,
        60,
        text="13-Point Gaze Calibration Sequence\nLook steadily at the pulsing cyan target dot on each step.",
        fill="#EEEEEE",
        font=("Helvetica", 20, "bold"),
        justify="center",
    )

    progress_text = canvas.create_text(
        screen_w // 2,
        105,
        text="",
        fill="#00E5FF",
        font=("Helvetica", 14),
        justify="center",
    )

    current_point_idx = [0]
    target_circle = canvas.create_oval(0, 0, 0, 0, fill="#00E5FF", outline="#FFFFFF", width=3)
    pulse_ring = canvas.create_oval(0, 0, 0, 0, outline="#00E5FF", width=2)
    step_samples: list[tuple[float, float, float, float]] = []

    def _show_next_point() -> None:
        if current_point_idx[0] >= len(grid):
            root.destroy()
            return

        tx, ty = grid[current_point_idx[0]]
        px = int(tx * screen_w)
        py = int(ty * screen_h)

        idx = current_point_idx[0] + 1
        canvas.itemconfig(progress_text, text=f"Point {idx} of {len(grid)}")

        r = 16
        canvas.coords(target_circle, px - r, py - r, px + r, py + r)
        canvas.coords(pulse_ring, px - r - 8, py - r - 8, px + r + 8, py + r + 8)

        step_samples.clear()
        # Collect samples with blink & head movement filtering
        _collect_sample(0, (tx, ty))

    def _collect_sample(sample_count: int, target_coord: tuple[float, float]) -> None:
        if sample_count >= samples_per_point:
            if len(step_samples) >= 4:
                # Median aggregation across steady frames
                med_u = float(np.median([s[0] for s in step_samples]))
                med_v = float(np.median([s[1] for s in step_samples]))
                med_yaw = float(np.median([s[2] for s in step_samples]))
                med_pitch = float(np.median([s[3] for s in step_samples]))
                collected_pairs.append(((med_u, med_v, med_yaw, med_pitch), target_coord))

            current_point_idx[0] += 1
            root.after(180, _show_next_point)
            return

        est = tracker.estimate_gaze()
        # Frame filtering: Blink check & head rotation limit
        if est.face_detected and est.eyes_detected and est.raw_point:
            yaw = getattr(est, "yaw", 0.0)
            pitch = getattr(est, "pitch", 0.0)
            if abs(yaw) < 35.0 and abs(pitch) < 30.0:  # Head rotation limit check
                step_samples.append((est.raw_point[0], est.raw_point[1], yaw, pitch))

        root.after(55, lambda: _collect_sample(sample_count + 1, target_coord))

    root.after(500, _show_next_point)
    root.mainloop()

    if len(collected_pairs) >= 6:
        success = calibration.calibrate(collected_pairs)
        if success:
            print(f"✅ 13-Point Ridge Calibration Complete! RMSE: {calibration.rmse_px:.1f}px ({calibration.rmse_deg:.2f}°)")
            print(f"💾 Saved to {CALIBRATION_FILE_DEFAULT}")
            return True

    print("⚠️ Calibration incomplete (not enough valid frames captured).")
    return False
