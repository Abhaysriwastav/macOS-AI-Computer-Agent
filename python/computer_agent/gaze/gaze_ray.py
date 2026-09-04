from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from .head_pose import HeadPoseEstimate


@dataclass(slots=True)
class GazeRayEstimate:
    """Estimated 3D gaze ray and geometric screen intersection."""

    world_gaze_vector: np.ndarray  # 3D unit vector in camera world space
    eye_world_pos: np.ndarray  # 3D eye position in camera world space
    screen_point_geom: tuple[float, float]  # Normalized geometric screen estimate (0..1, 0..1)
    yaw: float  # Combined gaze yaw
    pitch: float  # Combined gaze pitch


class GazeRayIntersection:
    """Intersects 3D head-pose and eye-optical vectors with the calibrated display screen plane."""

    def __init__(
        self,
        screen_width_mm: float = 304.1,  # 13.6-inch MacBook Air screen width in mm
        screen_height_mm: float = 196.4,  # 13.6-inch MacBook Air screen height in mm
        camera_offset_y_mm: float = 10.0,  # Camera is ~10mm above screen top center
        default_user_dist_mm: float = 550.0,  # Typical laptop viewing distance
    ) -> None:
        self.screen_width_mm = screen_width_mm
        self.screen_height_mm = screen_height_mm
        self.camera_offset_y_mm = camera_offset_y_mm
        self.default_user_dist_mm = default_user_dist_mm

        # Relative 3D position of eyes in head model (mm)
        self.left_eye_in_head = np.array([-32.0, 30.0, -35.0], dtype=np.float64)
        self.right_eye_in_head = np.array([32.0, 30.0, -35.0], dtype=np.float64)

    def compute_ray_intersection(
        self,
        head_pose: HeadPoseEstimate,
        pupil_offsets: list[tuple[float, float]] | None = None,
    ) -> GazeRayEstimate:
        """Combines head rotation and eye-in-socket offsets into world gaze vector and intersects display."""
        R_head = head_pose.rotation_matrix
        t_head = head_pose.translation_vector.ravel()

        # 1. Compute Eye-in-Socket local direction angles (radians)
        # Pupil offset: (0..1, 0..1) where 0.5 is center
        if pupil_offsets and len(pupil_offsets) > 0:
            avg_u = sum(p[0] for p in pupil_offsets) / len(pupil_offsets)
            avg_v = sum(p[1] for p in pupil_offsets) / len(pupil_offsets)
            # Invert horizontal axis (webcam mirror)
            delta_u = (0.5 - avg_u) * 2.0  # -1.0 to 1.0
            delta_v = (avg_v - 0.5) * 2.0  # -1.0 to 1.0
        else:
            delta_u = 0.0
            delta_v = 0.0

        # Optical eye rotation angles relative to head (degrees)
        max_eye_angle_deg = 28.0
        eye_yaw_deg = delta_u * max_eye_angle_deg
        eye_pitch_deg = delta_v * max_eye_angle_deg

        eye_yaw_rad = math.radians(eye_yaw_deg)
        eye_pitch_rad = math.radians(eye_pitch_deg)

        # Local eye gaze direction vector in head coordinate system
        v_eye_local = np.array(
            [
                math.sin(eye_yaw_rad) * math.cos(eye_pitch_rad),
                math.sin(eye_pitch_rad),
                math.cos(eye_yaw_rad) * math.cos(eye_pitch_rad),
            ],
            dtype=np.float64,
        )
        norm = np.linalg.norm(v_eye_local)
        if norm > 1e-6:
            v_eye_local /= norm

        # 2. Transform to World Camera Coordinate System
        v_world = R_head @ v_eye_local
        v_world_norm = np.linalg.norm(v_world)
        if v_world_norm > 1e-6:
            v_world /= v_world_norm

        # Center point between eyes in world space
        mid_eye_in_head = (self.left_eye_in_head + self.right_eye_in_head) / 2.0
        p_eye_world = t_head + R_head @ mid_eye_in_head

        # Ensure user distance is reasonable (between 300mm and 1200mm)
        user_z = abs(p_eye_world[2])
        if user_z < 200.0 or user_z > 1500.0:
            user_z = self.default_user_dist_mm
            p_eye_world[2] = -user_z

        # 3. Intersect Screen Plane (Screen is at Z = 0 in camera coordinate frame)
        # Ray equation: p(t) = p_eye_world + t * v_world
        # We seek t such that p_z(t) = 0 => t = -p_eye_world[2] / v_world[2]
        vz = v_world[2]
        if abs(vz) > 1e-4:
            t = (0.0 - p_eye_world[2]) / vz
            if t < 0:  # User looking backwards, project forward
                t = abs(p_eye_world[2])
        else:
            t = abs(p_eye_world[2])

        intersect_x_mm = p_eye_world[0] + t * v_world[0]
        intersect_y_mm = p_eye_world[1] + t * v_world[1]

        # 4. Map mm on display to normalized screen coordinates [0, 1]
        # Camera is at (0, 0, 0), top-center of screen is (0, -camera_offset_y_mm)
        # Display spans [-screen_width_mm/2, screen_width_mm/2] in X
        # and [-camera_offset_y_mm - screen_height_mm, -camera_offset_y_mm] in Y
        norm_x = (intersect_x_mm + (self.screen_width_mm / 2.0)) / max(1.0, self.screen_width_mm)
        norm_y = (-intersect_y_mm - self.camera_offset_y_mm) / max(1.0, self.screen_height_mm)

        norm_x = max(0.0, min(1.0, float(norm_x)))
        norm_y = max(0.0, min(1.0, float(norm_y)))

        combined_yaw = head_pose.yaw + eye_yaw_deg
        combined_pitch = head_pose.pitch + eye_pitch_deg

        return GazeRayEstimate(
            world_gaze_vector=v_world,
            eye_world_pos=p_eye_world,
            screen_point_geom=(norm_x, norm_y),
            yaw=combined_yaw,
            pitch=combined_pitch,
        )
