from __future__ import annotations

from unittest.mock import MagicMock

from computer_agent.agents.intent_router import IntentRouter
from computer_agent.agents.master import MasterAgent
from computer_agent.agents.ui_interaction import UIInteractionAgent
from computer_agent.safety.verifier import ActionVerifier
from computer_agent.speech.audio_capture import AudioCapture
from computer_agent.speech.stt import WhisperCppSTT
from computer_agent.speech.tts import SystemTTS
from computer_agent.speech.vad import VoiceActivityDetector
from computer_agent.tools.action_executor import ActionExecutor
from computer_agent.voice.pipeline import VoicePipeline


def test_intent_router_free_form_dictation_fallback() -> None:
    router = IntentRouter()

    # Free-form speech falls back to dictation
    assert router.route("The room is very quiet today") == "dictation"
    assert router.route("The quarterly review is scheduled for tomorrow at two o'clock") == "dictation"
    assert router.route("Write a memo to the team about our upcoming sprint goals") == "dictation"
    assert router.route("Today is a wonderful sunny day in Zurich") == "dictation"

    # Explicit fallback_to_dictation=False retains complex_path
    assert router.route("The room is very quiet today", fallback_to_dictation=False) == "complex_path"

    # Structured fast-path commands must NOT be routed to dictation
    assert router.route("open Safari") == "fast_path"
    assert router.route("close Safari") == "fast_path"
    assert router.route("click Save") == "fast_path"
    assert router.route("take a screenshot") == "fast_path"
    assert router.route("remind me in 5 minutes to submit report") == "fast_path"
    assert router.route("delete write text") == "fast_path"

    # Multi-agent compound tasks route to complex_path for supervisor planning
    assert router.route("find report.pdf and open it") == "complex_path"
    assert router.route("search financial summary then send email to boss") == "complex_path"


def test_master_agent_dictation_fallback_routes_to_ui_interaction() -> None:
    mock_ui = MagicMock(spec=UIInteractionAgent)
    mock_ui.type_text.return_value = {
        "status": "ok",
        "agent": "ui_interaction",
        "action": "type_text",
        "chars_typed": 32,
    }

    master = MasterAgent(ui_agent=mock_ui)
    dictation_text = "This is a continuous dictated thought."
    res = master.handle(dictation_text)

    assert res["status"] == "ok"
    assert res["route"] == "dictation"
    assert res["agent"] == "ui_interaction"
    assert res["result"]["action"] == "type_text"
    assert res["result"]["text"] == dictation_text
    assert res["result"]["dictation"] is True

    mock_ui.type_text.assert_called_once_with(dictation_text, press_enter=False)


def test_master_agent_dictation_disabled_returns_idle() -> None:
    master = MasterAgent(fallback_to_dictation=False)
    res = master.handle("The room is very quiet today")
    assert res["status"] == "idle"
    assert res["route"] == "complex_path"


def test_voice_pipeline_dictation_typing_and_silent_tts() -> None:
    mock_executor = MagicMock(spec=ActionExecutor)
    mock_executor.execute.return_value = {"status": "ok", "action": "type_text", "chars_typed": 28}

    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
        executor=mock_executor,
        enable_dictation=True,
    )

    dictation_speech = "Drafting an important design document"
    result = pipeline.run_agent(dictation_speech)

    assert result["status"] == "ok"
    assert result["intent"] == "dictation"
    assert result["agent_response"]["route"] == "dictation"
    assert result["verification"]["status"] == "verified"
    # TTS should be completely silent to avoid microphone audio feedback
    assert result["tts"]["text"] == ""
    assert result["tts"]["is_playing"] is False

    mock_executor.execute.assert_called_once_with("type_text", {"text": dictation_speech, "press_enter": False}, user_confirmed=True)


def test_voice_pipeline_ignores_speech_when_dictation_disabled() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
        enable_dictation=False,
    )

    result = pipeline.process(transcript="The room is very quiet today")

    assert result["status"] == "idle"
    assert result["intent"] is None
    assert result["agent_response"]["status"] == "ignored"


def test_continuous_vad_boundary_splitting_parameters() -> None:
    class FakeContinuousCapture:
        sample_rate = 16000
        calls = 0

        def capture_frame(self):
            self.calls += 1
            # 5 voiced frames, followed by 15 silence frames, followed by 5 voiced frames
            if 1 <= self.calls <= 5:
                return [0.5] * 1024
            if 6 <= self.calls <= 20:
                return [0.0] * 1024  # 15 silent frames
            if 21 <= self.calls <= 25:
                return [0.5] * 1024  # more speech
            return [0.0] * 1024

    pipeline = VoicePipeline(
        capture=FakeContinuousCapture(),
        vad=VoiceActivityDetector(threshold=0.01),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
    )

    # In continuous mode with silence_frames_to_stop=25, 15 silent frames will NOT cut off recording
    segment = pipeline.capture_voice_segment(continuous=True)
    # Total frames should capture both speech segments because silence pause (15 frames) < threshold (25 frames)
    assert len(segment) >= 25 * 1024
