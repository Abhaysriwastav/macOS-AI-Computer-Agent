from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None


@dataclass(slots=True)
class HeadPoseEstimate:
    """Estimated 3D head pose and orientation."""

    rotation_matrix: np.ndarray  # 3x3 rotation matrix
    translation_vector: np.ndarray  # 3x1 translation vector (in mm)
    yaw: float  # Horizontal angle (degrees, + right, - left)
    pitch: float  # Vertical angle (degrees, + down, - up)
    roll: float  # Tilt angle (degrees)
    success: bool = True


class HeadPoseEstimator:
    """Estimates 3D head pose via solvePnP using standard 3D anthropometric facial landmarks."""

    # Canonical 3D anthropometric face model in mm (+Y points down, +Z points towards camera)
    MODEL_POINTS_3D = np.array(
        [
            (0.0, 0.0, 0.0),  # 0: Nose tip
            (0.0, 330.0, -65.0),  # 1: Chin
            (-225.0, -170.0, -135.0),  # 2: Left eye outer corner
            (225.0, -170.0, -135.0),  # 3: Right eye outer corner
            (-150.0, 150.0, -125.0),  # 4: Left mouth corner
            (150.0, 150.0, -125.0),  # 5: Right mouth corner
        ],
        dtype=np.float64,
    )

    def __init__(self, frame_width: int = 640, frame_height: int = 480) -> None:
        self.frame_width = frame_width
        self.frame_height = frame_height
        self._init_camera_matrix(frame_width, frame_height)

    def _init_camera_matrix(self, width: int, height: int) -> None:
        focal_length = float(width)
        center = (width / 2.0, height / 2.0)
        self.camera_matrix = np.array(
            [
                [focal_length, 0.0, center[0]],
                [0.0, focal_length, center[1]],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )
        self.dist_coeffs = np.zeros((4, 1), dtype=np.float64)

    def estimate_pose(
        self,
        face_rect: tuple[int, int, int, int],
        left_eye_center: tuple[float, float] | None = None,
        right_eye_center: tuple[float, float] | None = None,
    ) -> HeadPoseEstimate:
        """Estimates 3D head rotation matrix and translation vector using face landmarks."""
        fx, fy, fw, fh = face_rect

        # Derive 2D keypoints geometrically from face box and detected eyes
        lex = left_eye_center[0] if left_eye_center else fx + 0.28 * fw
        ley = left_eye_center[1] if left_eye_center else fy + 0.35 * fh
        rex = right_eye_center[0] if right_eye_center else fx + 0.72 * fw
        rey = right_eye_center[1] if right_eye_center else fy + 0.35 * fh

        nose_x = fx + 0.50 * fw
        nose_y = fy + 0.55 * fh
        chin_x = fx + 0.50 * fw
        chin_y = fy + 0.92 * fh
        mouth_l_x = fx + 0.32 * fw
        mouth_l_y = fy + 0.78 * fh
        mouth_r_x = fx + 0.68 * fw
        mouth_r_y = fy + 0.78 * fh

        image_points = np.array(
            [
                (nose_x, nose_y),  # Nose tip
                (chin_x, chin_y),  # Chin
                (lex, ley),  # Left eye outer corner
                (rex, rey),  # Right eye outer corner
                (mouth_l_x, mouth_l_y),  # Left mouth corner
                (mouth_r_x, mouth_r_y),  # Right mouth corner
            ],
            dtype=np.float64,
        )

        if cv2 is None:
            return HeadPoseEstimate(
                rotation_matrix=np.eye(3, dtype=np.float64),
                translation_vector=np.array([[0.0], [0.0], [600.0]], dtype=np.float64),
                yaw=0.0,
                pitch=0.0,
                roll=0.0,
                success=False,
            )

        try:
            success, rvec, tvec = cv2.solvePnP(
                self.MODEL_POINTS_3D,
                image_points,
                self.camera_matrix,
                self.dist_coeffs,
                flags=cv2.SOLVEPNP_ITERATIVE,
            )
            if not success:
                raise ValueError("solvePnP failed")

            R, _ = cv2.Rodrigues(rvec)

            # Compute Euler angles (degrees) via RQ decomposition
            angles, _, _, _, _, _ = cv2.RQDecomp3x3(R)
            pitch = float(angles[0])
            yaw = float(angles[1])
            roll = float(angles[2])

            return HeadPoseEstimate(
                rotation_matrix=R,
                translation_vector=tvec,
                yaw=yaw,
                pitch=pitch,
                roll=roll,
                success=True,
            )
        except Exception:
            return HeadPoseEstimate(
                rotation_matrix=np.eye(3, dtype=np.float64),
                translation_vector=np.array([[0.0], [0.0], [600.0]], dtype=np.float64),
                yaw=0.0,
                pitch=0.0,
                roll=0.0,
                success=False,
            )
