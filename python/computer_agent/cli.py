from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_config
from .hardware import detect_hardware
from .logging_setup import configure_logging, get_logger
from .voice.pipeline import VoicePipeline


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="computer-agent")
    subparsers = parser.add_subparsers(dest="command")

    health = subparsers.add_parser("healthcheck", help="Print the health-check status")
    health.add_argument("--json", action="store_true", help="Emit JSON output")

    statusbar = subparsers.add_parser("statusbar", help="Launch the native macOS status bar menu app (🟢 / 🟡 / ⚪)")
    statusbar.add_argument("--test", action="store_true", help="Run status bar lifecycle test without blocking on event loop")

    listen = subparsers.add_parser("listen", help="Listen continuously for spoken commands with optional gaze tracking")
    listen.add_argument("--once", action="store_true", help="Process one transcript and exit")
    listen.add_argument("--continuous", "-c", action="store_true", default=False, help="Listen continuously for spoken commands (default behavior)")
    listen.add_argument("--transcript", type=str, default=None, help="Manual transcript used for testing / fallback")

    listen.add_argument("--vad-threshold", type=float, default=0.015, help="VAD sensitivity threshold for real microphone input")
    listen.add_argument("--gaze", action="store_true", help="Enable live webcam gaze tracking fusion")
    listen.add_argument("--overlay", action="store_true", help="Display visual gaze dot overlay while listening to voice")
    listen.add_argument("--show-pointer", action="store_true", help="Move mouse cursor with eye gaze while listening to voice")
    listen.add_argument("--calibrate", action="store_true", help="Run interactive 9-point screen calibration before starting")
    listen.add_argument("--camera", type=int, default=0, help="Webcam device index for gaze tracking")
    listen.add_argument("--hotkey", type=str, default="f12", help="Global shortcut to toggle gaze mouse control (default: F12)")
    listen.add_argument("--hold-key", action="store_true", help="Only move cursor while holding Option/Alt key")
    listen.add_argument("--deadzone", type=float, default=20.0, help="Deadzone threshold in pixels (default: 20px)")
    listen.add_argument("--dwell", type=float, default=0.0, help="Dwell fixation time in ms")
    listen.add_argument("--debug", action="store_true", help="Print VAD signal levels for tuning")

    gaze_cmd = subparsers.add_parser("gaze", help="Estimate eye gaze position from webcam")
    gaze_cmd.add_argument("--camera", type=int, default=0, help="Camera device index")
    gaze_cmd.add_argument("--calibrate", action="store_true", help="Run interactive 9-point screen calibration sequence")
    gaze_cmd.add_argument("--live", action="store_true", help="Continuously stream live gaze tracking in terminal")
    gaze_cmd.add_argument("--overlay", action="store_true", help="Display a non-intrusive translucent visual dot overlay (leaves mouse free)")
    gaze_cmd.add_argument("--show-pointer", action="store_true", help="Move the macOS mouse cursor to the estimated gaze position in real-time")
    gaze_cmd.add_argument("--hotkey", type=str, default="f12", help="Global shortcut to toggle gaze mouse control (default: F12)")
    gaze_cmd.add_argument("--hold-key", action="store_true", help="Only move mouse while holding down Option/Alt key")
    gaze_cmd.add_argument("--deadzone", type=float, default=20.0, help="Deadzone threshold in pixels to filter micro-jitter (default: 20px)")
    gaze_cmd.add_argument("--dwell", type=float, default=0.0, help="Dwell fixation time in ms before applying gaze target")
    gaze_cmd.add_argument("--json", action="store_true", help="Emit JSON output")

    return parser



from collections import deque
import threading
import time


def _run_listen_loop(
    *,
    transcript: str | None = None,
    once: bool = False,
    continuous: bool = False,
    vad_threshold: float = 0.015,
    enable_gaze: bool = False,
    enable_overlay: bool = False,
    enable_pointer: bool = False,
    camera_index: int = 0,
    toggle_hotkey: str = "f12",
    require_hold_key: bool = False,
    deadzone_px: float = 15.0,
    dwell_ms: float = 0.0,
    debug: bool = False,
) -> int:
    from .gaze.overlay import GazeOverlay
    from .gaze.pointer import GazePointer
    from .gaze.safety import GazeSafetyController
    from .gaze.tracker import GazeResult, WebcamGazeTracker
    from .persistence.reminders import ReminderDaemon

    pipeline = VoicePipeline()
    pipeline.vad.threshold = vad_threshold

    # Start background reminder monitoring daemon
    reminder_daemon = ReminderDaemon(repo=pipeline.executor.adapter.reminder_repo, check_interval_seconds=1.5)
    reminder_daemon.start()

    # Initialize live concurrent gaze tracking if requested
    gaze_active = enable_gaze or enable_overlay or enable_pointer

    tracker: WebcamGazeTracker | None = None
    overlay: GazeOverlay | None = None
    pointer: GazePointer | None = None
    gaze_thread: threading.Thread | None = None
    gaze_running = False
    latest_gaze_container = {"estimate": GazeResult(x=0.5, y=0.5)}

    if gaze_active:
        tracker = WebcamGazeTracker(camera_index=camera_index)
        if enable_overlay or (enable_gaze and not enable_pointer):
            overlay = GazeOverlay()
            overlay.start()

        safety = GazeSafetyController(
            deadzone_px=deadzone_px,
            enable_physical_override=True,
            override_cooldown=1.5,
            toggle_hotkey=toggle_hotkey,
            require_hold_key=require_hold_key,
            dwell_ms=dwell_ms,
        )
        pointer = GazePointer(safety=safety) if enable_pointer else None
        if pointer:
            pointer.start()

        tracker.start_camera(warmup_frames=5)
        gaze_running = True

        def _background_gaze_worker() -> None:
            while gaze_running:
                try:
                    if tracker:
                        est = tracker.estimate_gaze()
                        latest_gaze_container["estimate"] = est
                        if overlay and est.face_detected:
                            overlay.update_position(est.pixel_coords[0], est.pixel_coords[1])
                        if pointer:
                            pointer.move_cursor_safe(est.pixel_coords[0], est.pixel_coords[1], face_detected=est.face_detected)
                except Exception:
                    pass
                time.sleep(0.033)

        gaze_thread = threading.Thread(target=_background_gaze_worker, daemon=True)
        gaze_thread.start()

    if transcript:
        print(f"Processing transcript: {transcript!r}")
        latest_est = latest_gaze_container["estimate"]
        context = {"window_title": "Active Window", "gaze_point": (latest_est.x, latest_est.y)}
        result = pipeline.process(transcript=transcript, context=context)
        print(json.dumps(result, indent=2, sort_keys=True))
        reminder_daemon.stop()
        if gaze_running:
            gaze_running = False
            if pointer:
                pointer.stop()
            if overlay:
                overlay.stop()
            if tracker:
                tracker.stop_camera()
        return 0

    # Display selected audio device
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        dev_idx = pipeline.capture.device_index or pipeline.capture._pick_input_device_index()
        if dev_idx is not None and isinstance(devices, (list, tuple)) and dev_idx < len(devices):
            dev_info = devices[dev_idx]
            dev_name = dev_info.get("name", f"Device #{dev_idx}") if isinstance(dev_info, dict) else f"Device #{dev_idx}"
            print(f"🎤 Using Audio Input: {dev_name} (index {dev_idx})")
        else:
            print("🎤 Using default system microphone")
    except Exception:
        print("🎤 Using system microphone")

    if gaze_active:
        gaze_features: list[str] = ["live webcam tracking"]
        if overlay:
            gaze_features.append("visual dot overlay")
        if pointer:
            gaze_features.append(f"mouse pointer control [Toggle: {toggle_hotkey.upper()}]")
        print(f"👁️  Gaze Enabled: {' + '.join(gaze_features)}")

    if continuous:
        print("🎙️  Continuous Hands-Free Dictation & Command Mode Active")
    print("Listening for voice commands or continuous dictation... (e.g. 'Open Downloads', or speak naturally to type) Press Ctrl+C to stop.\n")

    pre_roll: deque[list[float]] = deque(maxlen=8)

    try:
        while True:
            sample = pipeline.capture_audio()
            pre_roll.append(sample)
            rms = (sum(v * v for v in sample) / len(sample)) ** 0.5 if sample else 0.0
            detected = pipeline.detect_voice(sample)
            if debug:
                print(f"VAD rms={rms:.6f} threshold={vad_threshold:.6f} detected={detected}")
            if not detected:
                continue

            print("🎙️  Voice detected! Listening to command...")
            initial_frames = list(pre_roll)
            pre_roll.clear()
            segment = pipeline.capture_voice_segment(initial_frames=initial_frames, continuous=continuous)
            if not segment:
                continue

            print("⚡ Transcribing audio...")
            spoken = pipeline.transcribe(samples=segment)
            if not spoken:
                print("⚠️  No speech recognized. Try speaking a bit louder or closer to the mic.")
                continue

            print(f"🗣️  Recognized: \"{spoken}\"")
            if debug:
                print(f"raw_transcript={spoken!r}")
                print(f"normalized_transcript={pipeline._normalize_command(spoken)!r}")
                print(f"matched_command={pipeline._match_command(spoken)}")

            latest_est = latest_gaze_container["estimate"]
            context = {"window_title": "Active Window", "gaze_point": (latest_est.x, latest_est.y)}
            result = pipeline.run_agent(spoken, context=context)
            if result.get("intent") == "dictation":
                print("✍️  Dictation streamed to active focus.")
            print(json.dumps(result, indent=2, sort_keys=True))
            if once:
                return 0

            # Wait for TTS response to finish playing so microphone does not hear computer's own speakers
            if hasattr(pipeline.tts, "wait_until_done"):
                pipeline.tts.wait_until_done(timeout=8.0)
            time.sleep(0.4)
            pre_roll.clear()
            pipeline.vad.reset()
    except KeyboardInterrupt:
        print("\nStopping listener...")
    finally:
        reminder_daemon.stop()
        gaze_running = False
        if pointer:
            pointer.stop()
        if overlay:
            overlay.stop()
        if tracker:
            tracker.stop_camera()


    return 0






def main(argv: list[str] | None = None) -> int:
    parser = _make_parser()
    args = parser.parse_args(argv)

    if args.command == "healthcheck":
        config = load_config()
        configure_logging()
        logger = get_logger("computer_agent.healthcheck")
        hw = detect_hardware()
        payload = {
            "app_name": config.app_name,
            "environment": config.environment,
            "debug": config.debug,
            "os_name": hw.os_name,
            "os_version": hw.os_version,
            "architecture": hw.architecture,
            "memory_total_gb": hw.memory_total_gb,
            "cpu_count": hw.cpu_count,
            "gpu_info": hw.gpu_info,
            "disk_free_gb": hw.disk_free_gb,
        }
        logger.info("healthcheck complete")
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(f"{config.app_name} OK | OS={hw.os_name} {hw.os_version} | arch={hw.architecture} | disk_free_gb={hw.disk_free_gb}")
        return 0

    if args.command == "statusbar":
        from .ui.status_bar import StatusBarApp
        app = StatusBarApp(headless=args.test)
        if args.test:
            app.setup_status_bar()
            app.set_state("listening")
            app.set_state("processing")
            app.set_state("idle")
            app.toggle_daemon()
            print("Status bar test completed successfully.")
            return 0
        print("Starting macOS status bar menu item. Look at top menu bar (🟢 / 🟡 / ⚪).")
        app.run()
        return 0

    if args.command == "gaze":
        import time
        from .gaze.overlay import GazeOverlay
        from .gaze.pointer import GazePointer
        from .gaze.safety import GazeSafetyController
        from .gaze.tracker import WebcamGazeTracker

        tracker = WebcamGazeTracker(camera_index=args.camera, deadzone_px=args.deadzone)

        if args.calibrate:
            print("Starting interactive 9-point screen calibration...")
            success = tracker.calibrate()
            tracker.stop_camera()
            if success:
                print("✅ Screen calibration successfully saved!")
            else:
                print("⚠️ Calibration process finished without saving.")
            return 0 if success else 1


        safety = GazeSafetyController(
            deadzone_px=args.deadzone,
            enable_physical_override=True,
            override_cooldown=1.5,
            toggle_hotkey=args.hotkey,
            require_hold_key=args.hold_key,
            dwell_ms=args.dwell,
        )
        pointer = GazePointer(safety=safety) if args.show_pointer else None

        if args.live or args.show_pointer or args.overlay:
            modes: list[str] = []
            if args.overlay:
                modes.append("visual dot overlay")
            if args.show_pointer:
                modes.append(f"mouse cursor control [Toggle: {args.hotkey.upper()}]")
            if args.hold_key:
                modes.append("hold Option/Alt to move")
            if not modes:
                modes.append("live console tracking")

            mode_str = " + ".join(modes)
            print(f"Starting {mode_str}... Press Ctrl+C to stop.\n")
            if pointer:
                pointer.start()
            tracker.start_camera(warmup_frames=5)

            try:
                while True:
                    est = tracker.estimate_gaze()

                    # Update visual overlay if active
                    if overlay and est.face_detected:
                        overlay.update_position(est.pixel_coords[0], est.pixel_coords[1])

                    # Safe pointer movement
                    pointer_status = ""
                    if pointer:
                        applied, reason = pointer.move_cursor_safe(est.pixel_coords[0], est.pixel_coords[1], face_detected=est.face_detected)
                        if applied:
                            pointer_status = " | Cursor: Active"
                        elif reason == "toggled_off":
                            pointer_status = f" | Cursor: Paused (press {args.hotkey.upper()})"
                        elif reason == "physical_mouse_override":
                            pointer_status = " | Cursor: Paused (physical mouse priority)"
                        elif reason == "hold_key_not_pressed":
                            pointer_status = " | Cursor: Ready (hold Option/Alt)"

                    status = "✅ Tracking" if est.face_detected else "🔍 Detecting face..."
                    print(
                        f"\r{status} | Normalized: ({est.x:.2f}, {est.y:.2f}) | Screen Pixels: ({est.pixel_coords[0]:4d}, {est.pixel_coords[1]:4d}) | Confidence: {est.confidence:.2f}{pointer_status}  ",
                        end="",
                        flush=True,
                    )
                    time.sleep(0.033)
            except KeyboardInterrupt:
                print("\nStopped gaze tracking.")
            finally:
                if pointer:
                    pointer.stop()
                if overlay:
                    overlay.stop()
                tracker.stop_camera()
            return 0

        tracker.start_camera(warmup_frames=5)
        est = tracker.estimate_gaze()
        tracker.stop_camera()


        payload = {
            "x": est.x,
            "y": est.y,
            "confidence": est.confidence,
            "pixel_coords": est.pixel_coords,
            "face_detected": est.face_detected,
            "eyes_detected": est.eyes_detected,
        }
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            status = "Face & Eyes Detected" if est.face_detected else "Face Not Detected"
            print(f"Gaze Estimate: ({est.x:.3f}, {est.y:.3f}) | Screen Pixels: {est.pixel_coords} | Confidence: {est.confidence:.2f} | Status: {status}")
        return 0


    if args.command == "listen":
        try:
            config = load_config()
            configure_logging()
        except FileNotFoundError:
            print("No configuration file found. Run from the repository root.", file=sys.stderr)
            return 1
        print(f"{config.app_name} is ready.")
        return _run_listen_loop(
            transcript=args.transcript,
            once=args.once,
            continuous=bool(args.continuous or not args.once),
            vad_threshold=args.vad_threshold,
            enable_gaze=args.gaze,
            enable_overlay=args.overlay,
            enable_pointer=args.show_pointer,
            camera_index=args.camera,
            toggle_hotkey=args.hotkey,
            require_hold_key=args.hold_key,
            deadzone_px=args.deadzone,
            dwell_ms=args.dwell,
            debug=args.debug,
        )


    try:
        config = load_config()
        configure_logging()
    except FileNotFoundError:
        print("No configuration file found. Run from the repository root.", file=sys.stderr)
        return 1

    print(f"{config.app_name} is ready.")
    return 0

