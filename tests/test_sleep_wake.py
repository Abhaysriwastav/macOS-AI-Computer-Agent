from __future__ import annotations

from unittest.mock import MagicMock

from computer_agent.speech.audio_capture import AudioCapture
from computer_agent.speech.vad import VoiceActivityDetector
from computer_agent.voice.pipeline import VoicePipeline
from computer_agent.voice.sleep_wake import SleepWakeObserver


def test_sleep_wake_observer_lifecycle() -> None:
    callback = MagicMock()
    observer = SleepWakeObserver(on_wake_callback=callback)

    assert observer.is_active is False
    assert observer.start() is True
    assert observer.is_active is True

    # Trigger wake
    observer.trigger_wake_for_testing()
    callback.assert_called_once()
    assert observer.wake_events_count == 1

    observer.stop()
    assert observer.is_active is False


def test_audio_capture_stream_resilience() -> None:
    capture = AudioCapture()
    assert capture.teardown_stream() is None
    assert capture.reinitialize_stream() is True


def test_voice_pipeline_handles_system_wake() -> None:
    mock_capture = MagicMock(spec=AudioCapture)
    mock_vad = MagicMock(spec=VoiceActivityDetector)

    pipeline = VoicePipeline(
        capture=mock_capture,
        vad=mock_vad,
    )

    # Simulate wake notification
    pipeline.sleep_wake.trigger_wake_for_testing()

    mock_capture.reinitialize_stream.assert_called_once()
    mock_vad.reset.assert_called_once()

    pipeline.close()
    assert pipeline.sleep_wake.is_active is False
