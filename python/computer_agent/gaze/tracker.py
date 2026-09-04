from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from .calibration import GazeCalibration, run_startup_calibration
from .gaze_ray import GazeRayEstimate, GazeRayIntersection
from .head_pose import HeadPoseEstimate, HeadPoseEstimator
from .smoothing import DeadzoneFixationFilter, MovingAverageFilter, OneEuroFilter, WeightedMovingAverageFilter

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None


@dataclass(slots=True)
class GazeResult:
    """Represents a computed 3D eye gaze estimate on display screen."""

    x: float
    y: float
    confidence: float = 1.0
    raw_point: tuple[float, float] = (0.5, 0.5)
    pixel_coords: tuple[int, int] = (960, 540)
    timestamp: float = field(default_factory=time.time)
    face_detected: bool = False
    eyes_detected: bool = False
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    head_pose: HeadPoseEstimate | None = None
    ray_estimate: GazeRayEstimate | None = None


class WebcamGazeTracker:
    """Hybrid head-pose and eye-vector gaze tracking with 13-point Ridge calibration and One-Euro temporal smoothing."""

    def __init__(
        self,
        smoothing_window: int = 8,
        camera_index: int = 0,
        use_one_euro: bool = True,
        calibration: GazeCalibration | None = None,
        deadzone_px: float = 30.0,
    ) -> None:
        self.smoothing_window = max(1, smoothing_window)
        self.camera_index = camera_index
        self.use_one_euro = use_one_euro
        self.calibration = calibration or GazeCalibration()

        self.head_pose_estimator = HeadPoseEstimator()
        self.gaze_ray_intersection = GazeRayIntersection()

        self.weighted_avg = WeightedMovingAverageFilter(window_size=self.smoothing_window)
        self.moving_avg = MovingAverageFilter(window_size=self.smoothing_window)
        self.filter_x = OneEuroFilter(freq=30.0, min_cutoff=0.20, beta=0.002, d_cutoff=1.0)
        self.filter_y = OneEuroFilter(freq=30.0, min_cutoff=0.20, beta=0.002, d_cutoff=1.0)
        self.fixation_filter = DeadzoneFixationFilter(deadzone_px=deadzone_px)

        self._smooth_face: list[float] | None = None
        self._cap: Any = None
        self._face_cascade: Any = None
        self._eye_cascade: Any = None
        self._last_estimate = GazeResult(x=0.5, y=0.5)

    def _init_cascades(self) -> bool:
        if cv2 is None:
            return False
        if self._face_cascade is None:
            try:
                self._face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
                self._eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
            except Exception:
                return False
        return not (self._face_cascade.empty() or self._eye_cascade.empty())

    def start_camera(self, warmup_frames: int = 5) -> bool:
        if cv2 is None:
            return False
        if self._cap is None or not self._cap.isOpened():
            try:
                self._cap = cv2.VideoCapture(self.camera_index)
                if not self._cap.isOpened():
                    self._cap = None
                    return False
                for _ in range(max(1, warmup_frames)):
                    ret, _ = self._cap.read()
                    if not ret:
                        break
                    time.sleep(0.02)
            except Exception:
                self._cap = None
                return False
        return True

    def stop_camera(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def estimate_pupil(self, eye_roi: Any) -> tuple[float, float] | None:
        """Finds center of mass of dark pupil region in eye ROI."""
        if eye_roi is None or getattr(eye_roi, "size", 0) == 0 or cv2 is None or np is None:
            return None
        try:
            gray = cv2.cvtColor(eye_roi, cv2.COLOR_BGR2GRAY) if len(eye_roi.shape) == 3 else eye_roi
            blurred = cv2.GaussianBlur(gray, (7, 7), 0)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(blurred)
            thresh_val = min(min_val + 25, 65)
            _, thresh = cv2.threshold(blurred, thresh_val, 255, cv2.THRESH_BINARY_INV)
            moments = cv2.moments(thresh)
            if moments["m00"] > 0:
                cx = moments["m10"] / moments["m00"] / eye_roi.shape[1]
                cy = moments["m01"] / moments["m00"] / eye_roi.shape[0]
                return (float(cx), float(cy))
            return (float(min_loc[0]) / eye_roi.shape[1], float(min_loc[1]) / eye_roi.shape[0])
        except Exception:
            pass
        return None

    def estimate_gaze_from_frame(self, frame: Any, timestamp: float | None = None) -> GazeResult:
        if frame is None or cv2 is None or not self._init_cascades():
            return self._last_estimate

        ts = timestamp if timestamp is not None else time.time()
        h, w = frame.shape[:2]
        proc_w = 640
        proc_h = int(h * (proc_w / max(1, w)))
        small = cv2.resize(frame, (proc_w, proc_h))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if len(small.shape) == 3 else small

        # 1. Detect Face
        faces = self._face_cascade.detectMultiScale(gray, scaleFactor=1.08, minNeighbors=3, minSize=(40, 40))
        if len(faces) == 0:
            return self._last_estimate

        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
        raw_fx, raw_fy, raw_fw, raw_fh = faces[0]

        # 2. Smooth Face Bounding Box to eliminate Haar flicker
        if self._smooth_face is None:
            self._smooth_face = [float(raw_fx), float(raw_fy), float(raw_fw), float(raw_fh)]
        else:
            face_alpha = 0.25
            self._smooth_face[0] += (raw_fx - self._smooth_face[0]) * face_alpha
            self._smooth_face[1] += (raw_fy - self._smooth_face[1]) * face_alpha
            self._smooth_face[2] += (raw_fw - self._smooth_face[2]) * face_alpha
            self._smooth_face[3] += (raw_fh - self._smooth_face[3]) * face_alpha

        fx = int(self._smooth_face[0])
        fy = int(self._smooth_face[1])
        fw = int(self._smooth_face[2])
        fh = int(self._smooth_face[3])

        # 3. Extract Eye ROIs & Detect Pupils
        left_eye_roi = gray[fy + int(0.20 * fh) : fy + int(0.55 * fh), fx + int(0.12 * fw) : fx + int(0.46 * fw)]
        right_eye_roi = gray[fy + int(0.20 * fh) : fy + int(0.55 * fh), fx + int(0.54 * fw) : fx + int(0.88 * fw)]

        pupil_offsets: list[tuple[float, float]] = []
        left_pupil = self.estimate_pupil(left_eye_roi)
        right_pupil = self.estimate_pupil(right_eye_roi)
        if left_pupil:
            pupil_offsets.append(left_pupil)
        if right_pupil:
            pupil_offsets.append(right_pupil)

        # 4. 3D Head Pose Estimation via solvePnP
        lex_center = (fx + 0.29 * fw, fy + 0.37 * fh)
        rex_center = (fx + 0.71 * fw, fy + 0.37 * fh)
        head_pose = self.head_pose_estimator.estimate_pose((fx, fy, fw, fh), lex_center, rex_center)

        # 5. Hybrid Head-Pose + Eye-Vector 3D Gaze Ray Intersection
        ray_est = self.gaze_ray_intersection.compute_ray_intersection(head_pose, pupil_offsets)
        raw_geom_x, raw_geom_y = ray_est.screen_point_geom

        # 6. Stage 1 Temporal Smoothing (Weighted Moving Average)
        w_x, w_y = self.weighted_avg.filter((raw_geom_x, raw_geom_y))

        # 7. Stage 2 Adaptive One-Euro Filter
        if self.use_one_euro:
            sx = self.filter_x.filter(w_x, ts)
            sy = self.filter_y.filter(w_y, ts)
        else:
            sx, sy = self.moving_avg.filter((w_x, w_y))

        # 8. Stage 3 Per-User 13-Point Ridge Regression Calibration
        screen_x, screen_y = self.calibration.map_to_screen((sx, sy), yaw=head_pose.yaw, pitch=head_pose.pitch)
        raw_px, raw_py = self.calibration.map_to_pixels((sx, sy), yaw=head_pose.yaw, pitch=head_pose.pitch)

        # 9. Stage 4 Deadzone Fixation Filtering
        final_px, final_py = self.fixation_filter.filter(float(raw_px), float(raw_py))
        final_norm_x = max(0.0, min(1.0, final_px / max(1, self.calibration.screen_width)))
        final_norm_y = max(0.0, min(1.0, final_py / max(1, self.calibration.screen_height)))

        self._last_estimate = GazeResult(
            x=final_norm_x,
            y=final_norm_y,
            confidence=0.94 if len(pupil_offsets) >= 2 and head_pose.success else 0.80,
            raw_point=(raw_geom_x, raw_geom_y),
            pixel_coords=(int(round(final_px)), int(round(final_py))),
            timestamp=ts,
            face_detected=True,
            eyes_detected=len(pupil_offsets) > 0,
            yaw=head_pose.yaw,
            pitch=head_pose.pitch,
            roll=head_pose.roll,
            head_pose=head_pose,
            ray_estimate=ray_est,
        )
        return self._last_estimate

    def estimate_gaze(self) -> GazeResult:
        """Captures a live frame from webcam and computes smoothed screen gaze coordinates."""
        if not self.start_camera() or self._cap is None:
            return self._last_estimate

        ret, frame = self._cap.read()
        if not ret or frame is None:
            return self._last_estimate

        return self.estimate_gaze_from_frame(frame)

    def calibrate(self) -> bool:
        """Runs the interactive 13-point screen calibration sequence."""
        self.start_camera(warmup_frames=5)
        res = run_startup_calibration(self, self.calibration)
        return res

    def track(self, points: Sequence[tuple[float, float]]) -> tuple[float, float]:
        """Processes a sequence of raw gaze coordinates with temporal smoothing."""
        if not points:
            return (0.5, 0.5)

        if self.use_one_euro:
            self.filter_x.reset()
            self.filter_y.reset()
            smoothed_x, smoothed_y = points[-1]
            now = time.time()
            for idx, (x, y) in enumerate(points):
                t = now + idx * 0.033
                w_x, w_y = self.weighted_avg.filter((x, y))
                smoothed_x = self.filter_x.filter(w_x, t)
                smoothed_y = self.filter_y.filter(w_y, t)
            return (max(0.0, min(1.0, smoothed_x)), max(0.0, min(1.0, smoothed_y)))

        xs = [x for x, _ in points[-self.smoothing_window :]]
        ys = [y for _, y in points[-self.smoothing_window :]]
        smoothed_x = sum(xs) / len(xs)
        smoothed_y = sum(ys) / len(ys)
        return (max(0.0, min(1.0, smoothed_x)), max(0.0, min(1.0, smoothed_y)))
