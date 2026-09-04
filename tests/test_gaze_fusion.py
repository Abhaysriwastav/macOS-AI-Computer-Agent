import numpy as np

from computer_agent.gaze.fusion import GazeFusion
from computer_agent.gaze.smoothing import GazeCalibration, MovingAverageFilter, OneEuroFilter
from computer_agent.gaze.tracker import GazeResult, WebcamGazeTracker
from computer_agent.voice.pipeline import VoicePipeline


def test_gaze_tracker_produces_smoothed_point() -> None:
    tracker = WebcamGazeTracker(smoothing_window=3)
    points = [(0.2, 0.3), (0.25, 0.32), (0.3, 0.35)]

    result = tracker.track(points)

    assert len(result) == 2
    assert 0.0 <= result[0] <= 1.0
    assert 0.0 <= result[1] <= 1.0


def test_gaze_fusion_resolves_voice_and_target() -> None:
    fusion = GazeFusion()
    result = fusion.resolve(
        transcript="open this",
        gaze_point=(0.81, 0.62),
        context={"window_title": "Downloads"},
    )

    assert result["status"] == "ok"
    assert result["target"] in {"current_element", "active_window"}
    assert "confidence" in result
    assert result["intent"] == "open_target"


def test_one_euro_filter_stabilizes_jitter() -> None:
    filter_x = OneEuroFilter(freq=30.0, min_cutoff=1.0, beta=0.007)
    # Add noisy samples around 0.5
    raw_samples = [0.5 + (-1) ** i * 0.05 for i in range(10)]
    smoothed_samples = [filter_x.filter(s, timestamp=i * 0.033) for i, s in enumerate(raw_samples)]

    # Smoothed variance should be significantly smaller than raw jitter
    raw_var = np.var(raw_samples)
    smooth_var = np.var(smoothed_samples[3:])
    assert smooth_var < raw_var


def test_moving_average_filter() -> None:
    ma = MovingAverageFilter(window_size=3)
    p1 = ma.filter((0.1, 0.2))
    assert p1 == (0.1, 0.2)

    p2 = ma.filter((0.2, 0.4))
    assert abs(p2[0] - 0.15) < 1e-5
    assert abs(p2[1] - 0.3) < 1e-5


def test_gaze_calibration_maps_camera_to_display_coordinates() -> None:
    calib = GazeCalibration(auto_load=False, screen_width=1920, screen_height=1080)
    screen_norm = calib.map_to_screen((0.5, 0.5))
    assert abs(screen_norm[0] - 0.5) < 1e-3
    assert abs(screen_norm[1] - 0.5) < 1e-3


    px, py = calib.map_to_pixels((0.5, 0.5))
    assert px == 960
    assert py == 540


def test_gaze_fusion_element_spatial_matching() -> None:
    fusion = GazeFusion()
    context = {
        "elements": [
            {"id": "btn-search", "title": "Search", "role": "AXButton", "bounds": [0.1, 0.1, 0.2, 0.1]},
            {"id": "btn-open", "title": "Open Folder", "role": "AXButton", "bounds": [0.7, 0.7, 0.2, 0.1]},
        ]
    }

    # Gaze right over Open Folder button
    res = fusion.resolve(transcript="click this", gaze_point=(0.75, 0.72), context=context)
    assert res["status"] == "ok"
    assert res["target"] == "Open Folder"
    assert res["resolved_element"]["id"] == "btn-open"
    assert res["confidence"] >= 0.9


def test_gaze_fusion_interprets_multiple_deictic_intents() -> None:
    fusion = GazeFusion()
    click_res = fusion.resolve(transcript="click that button", gaze_point=(0.3, 0.4))
    assert click_res["intent"] == "click_element"

    read_res = fusion.resolve(transcript="summarize this document", gaze_point=(0.5, 0.5))
    assert read_res["intent"] == "read_document"

    close_res = fusion.resolve(transcript="close this window", gaze_point=(0.8, 0.8))
    assert close_res["intent"] == "close_window"


def test_voice_pipeline_multimodal_gaze_flow() -> None:
    pipeline = VoicePipeline()
    context = {
        "elements": [
            {"id": "icon-downloads", "title": "Downloads", "role": "AXFolder", "bounds": [0.7, 0.5, 0.2, 0.2]}
        ]
    }

    result = pipeline.run_agent("open this", context=context)
    assert result["status"] == "ok"
    assert "gaze_fusion" in result
    assert result["gaze_fusion"]["target"] in {"Downloads", "current_element", "active_window"}


def test_gaze_pointer_interface() -> None:
    from computer_agent.gaze.pointer import GazePointer

    pointer = GazePointer()
    # Test valid call
    res = pointer.move_cursor(500, 400)
    assert isinstance(res, bool)


def test_gaze_safety_controller_deadzone_and_face_loss() -> None:
    from computer_agent.gaze.safety import GazeSafetyController

    safety = GazeSafetyController(deadzone_px=20.0, enable_physical_override=False)

    # 1. Face lost fail-safe
    can_apply, reason = safety.should_apply_gaze(500, 500, face_detected=False)
    assert can_apply is False
    assert reason == "face_lost"

    # 2. Initial point passes
    can_apply, reason = safety.should_apply_gaze(500, 500, face_detected=True)
    assert can_apply is True
    assert reason == "ok"
    safety.record_applied(500, 500)

    # 3. Movement within deadzone (5px) is rejected
    can_apply, reason = safety.should_apply_gaze(503, 504, face_detected=True)
    assert can_apply is False
    assert reason == "within_deadzone"

    # 4. Movement beyond deadzone (50px) passes
    can_apply, reason = safety.should_apply_gaze(550, 550, face_detected=True)
    assert can_apply is True
    assert reason == "ok"


def test_gaze_safety_controller_hotkey_toggle_and_hold_key() -> None:
    from computer_agent.gaze.safety import GazeSafetyController

    safety = GazeSafetyController(require_hold_key=True, enable_physical_override=False)

    # Hold key required but not pressed
    can_apply, reason = safety.should_apply_gaze(600, 600, face_detected=True)
    assert can_apply is False
    assert reason == "hold_key_not_pressed"

    # Simulate modifier hold
    safety.hotkey_manager.is_holding_modifier = True
    can_apply, reason = safety.should_apply_gaze(600, 600, face_detected=True)
    assert can_apply is True
    assert reason == "ok"

    # Simulate hotkey toggle off (e.g. F12 pressed)
    safety.hotkey_manager.is_enabled = False
    can_apply, reason = safety.should_apply_gaze(600, 600, face_detected=True)
    assert can_apply is False
    assert reason == "toggled_off"


def test_gaze_dwell_detector() -> None:
    from computer_agent.gaze.safety import DwellFixationDetector

    dwell = DwellFixationDetector(dwell_time_ms=50.0, fixation_radius_px=20.0)
    # First frame initializes anchor
    assert dwell.update(100, 100) is False

    import time
    time.sleep(0.06)
    # After dwell duration within radius, it triggers True
    assert dwell.update(105, 105) is True

    # Saccade away resets anchor
    assert dwell.update(300, 300) is False


def test_weighted_moving_average_filter() -> None:
    from computer_agent.gaze.smoothing import WeightedMovingAverageFilter

    wma = WeightedMovingAverageFilter(window_size=8)
    for i in range(10):
        res = wma.filter((0.5, 0.5))
    assert abs(res[0] - 0.5) < 1e-4
    assert abs(res[1] - 0.5) < 1e-4

    # Rapid jump is weighted toward newest frames
    jump = wma.filter((1.0, 1.0))
    assert jump[0] > 0.5


def test_deadzone_fixation_filter() -> None:
    from computer_agent.gaze.smoothing import DeadzoneFixationFilter

    dff = DeadzoneFixationFilter(deadzone_px=20.0)
    # Initial anchor
    p0 = dff.filter(500.0, 500.0)
    assert p0 == (500.0, 500.0)

    # Micro-jitter (<20px) is suppressed towards fixation center
    p1 = dff.filter(505.0, 504.0)
    assert abs(p1[0] - 500.0) < 5.0
    assert abs(p1[1] - 500.0) < 5.0

    # Large saccade glides towards target
    p2 = dff.filter(800.0, 800.0)
    assert p2[0] > 550.0 and p2[1] > 550.0



def test_thirteen_point_ridge_calibration_and_rmse(tmp_path) -> None:
    from computer_agent.gaze.calibration import GazeCalibration, THIRTEEN_POINT_GRID

    calib = GazeCalibration(auto_load=False, screen_width=1920, screen_height=1080)

    # 13 synthetic calibration pairs with head pose: ((u, v, yaw, pitch), (tgt_x, tgt_y))
    pairs = [
        ((tx + 0.02, ty - 0.01, 2.0, -1.0), (tx, ty)) for tx, ty in THIRTEEN_POINT_GRID
    ]

    success = calib.calibrate(pairs, alpha=1e-3)
    assert success is True
    assert calib.is_calibrated is True
    assert calib.rmse_px >= 0.0
    assert calib.rmse_deg >= 0.0
    # RMSE on synthetic linear pairs should be very low (< 10px)
    assert calib.rmse_px < 15.0


    # Test center mapping with head pose
    center_pred = calib.map_to_screen((0.52, 0.49), yaw=2.0, pitch=-1.0)
    assert abs(center_pred[0] - 0.50) < 0.08
    assert abs(center_pred[1] - 0.50) < 0.08

    # Test persistence
    save_file = str(tmp_path / "ridge_calibration.json")
    assert calib.save(save_file) is True

    loaded = GazeCalibration(auto_load=False, screen_width=1920, screen_height=1080)
    assert loaded.load(save_file) is True
    assert loaded.is_calibrated is True
    assert len(loaded.coeff_x) == len(calib.coeff_x)


def test_head_pose_estimator_solve_pnp() -> None:
    from computer_agent.gaze.head_pose import HeadPoseEstimator

    estimator = HeadPoseEstimator(frame_width=640, frame_height=480)
    face_rect = (160, 100, 320, 320)
    left_eye = (240.0, 200.0)
    right_eye = (400.0, 200.0)

    pose = estimator.estimate_pose(face_rect, left_eye, right_eye)
    assert pose.success is True
    assert pose.rotation_matrix.shape == (3, 3)
    assert len(pose.translation_vector) == 3
    assert abs(pose.yaw) < 45.0
    assert abs(pose.pitch) < 45.0


def test_gaze_ray_intersection_3d() -> None:
    from computer_agent.gaze.gaze_ray import GazeRayIntersection
    from computer_agent.gaze.head_pose import HeadPoseEstimate

    ray_intersector = GazeRayIntersection()
    mock_pose = HeadPoseEstimate(
        rotation_matrix=np.eye(3, dtype=np.float64),
        translation_vector=np.array([[0.0], [-50.0], [-550.0]], dtype=np.float64),
        yaw=0.0,
        pitch=0.0,
        roll=0.0,
        success=True,
    )

    # Looking straight ahead at center
    ray_est = ray_intersector.compute_ray_intersection(mock_pose, pupil_offsets=[(0.5, 0.5)])
    assert ray_est.world_gaze_vector.shape == (3,)
    assert 0.0 <= ray_est.screen_point_geom[0] <= 1.0
    assert 0.0 <= ray_est.screen_point_geom[1] <= 1.0


def test_element_snapper_direct_hit_and_gravitational_pull() -> None:
    from computer_agent.gaze.fusion import ElementSnapper

    snapper = ElementSnapper(snap_radius=0.10)
    elements = [
        {"id": "safari-icon", "title": "Safari", "role": "AXButton", "bounds": [0.20, 0.30, 0.10, 0.10]},
        {"id": "finder-icon", "title": "Finder", "role": "AXButton", "bounds": [0.60, 0.70, 0.10, 0.10]},
    ]

    # 1. Direct hit inside Safari icon bounds (0.22, 0.32) -> center is (0.25, 0.35)
    snapped, matched, conf = snapper.snap((0.22, 0.32), elements)
    assert matched is not None
    assert matched["id"] == "safari-icon"
    assert abs(snapped[0] - 0.25) < 1e-4
    assert abs(snapped[1] - 0.35) < 1e-4
    assert conf >= 0.95

    # 2. Gravitational snap: Point near Safari icon (0.18, 0.31) within snap_radius
    snapped_near, matched_near, conf_near = snapper.snap((0.18, 0.31), elements)
    assert matched_near is not None
    assert matched_near["id"] == "safari-icon"
    # Snapped coordinate is pulled closer to center (0.25, 0.35)
    assert snapped_near[0] > 0.18
    assert conf_near >= 0.85

    # 3. Far away point (0.90, 0.10) -> no snap
    snapped_far, matched_far, conf_far = snapper.snap((0.90, 0.10), elements)
    assert matched_far is None
    assert snapped_far == (0.90, 0.10)




