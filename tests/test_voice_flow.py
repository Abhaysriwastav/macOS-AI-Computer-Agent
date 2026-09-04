from computer_agent.agents.master import MasterAgent
from computer_agent.cli import main
from computer_agent.safety.verifier import ActionVerifier
from computer_agent.speech.audio_capture import AudioCapture
from computer_agent.speech.stt import WhisperCppSTT
from computer_agent.speech.tts import SystemTTS
from computer_agent.speech.vad import VoiceActivityDetector
from computer_agent.voice.pipeline import VoicePipeline


def test_audio_capture_prefers_builtin_mic_over_virtual_input(monkeypatch) -> None:
    devices = [
        {"name": "BlackHole 2ch", "max_input_channels": 2, "hostapi": "Core Audio"},
        {"name": "Built-in Microphone", "max_input_channels": 1, "hostapi": "Core Audio"},
        {"name": "USB Audio Device", "max_input_channels": 2, "hostapi": "Core Audio"},
    ]

    monkeypatch.setattr("computer_agent.speech.audio_capture.sd.query_devices", lambda *args, **kwargs: devices)

    assert AudioCapture._pick_input_device_index() == 1


def test_voice_pipeline_handles_open_downloads() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    result = pipeline.process(transcript="Open Downloads")

    assert result["status"] == "ok"
    assert result["intent"] == "open_downloads"
    assert result["verification"]["status"] == "verified"
    assert result["tts"]["text"] == "Opening Downloads"


def test_cli_listen_command_accepts_transcript_and_runs_once(capsys) -> None:
    exit_code = main(["listen", "--once", "--transcript", "Open Downloads"])
    output = capsys.readouterr().out.lower()

    assert exit_code == 0
    assert "open downloads" in output


def test_voice_pipeline_collects_a_voice_segment_before_transcribing() -> None:
    class FakeCapture:
        sample_rate = 16000

        def __init__(self) -> None:
            self.calls = 0

        def capture_frame(self):
            self.calls += 1
            if self.calls <= 2:
                return [0.0] * 1024
            if self.calls <= 6:
                return [0.4] * 1024
            return [0.0] * 1024

    class FakeSTT:
        def transcribe(self, audio_path: str) -> dict[str, str]:
            assert "voice" in audio_path
            return {"text": "Open Downloads"}

    pipeline = VoicePipeline(
        capture=FakeCapture(),
        vad=VoiceActivityDetector(threshold=0.01),
        stt=FakeSTT(),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    segment = pipeline.capture_voice_segment()
    assert len(segment) > 0
    assert pipeline.transcribe(samples=segment) == "Open Downloads"


def test_voice_pipeline_accepts_singular_download_and_finder_variants() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    download_result = pipeline.run_agent("open download")
    finder_result = pipeline.run_agent("launch Finder")

    assert download_result["status"] == "ok"
    assert download_result["intent"] == "open_downloads"
    assert finder_result["status"] == "ok"
    assert finder_result["intent"] == "launch_finder"


def test_voice_pipeline_accepts_common_spoken_variants() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    download_result = pipeline.run_agent("open the downloads folder")
    finder_result = pipeline.run_agent("launch the Finder app")

    assert download_result["status"] == "ok"
    assert download_result["intent"] == "open_downloads"
    assert finder_result["status"] == "ok"
    assert finder_result["intent"] == "launch_finder"


def test_voice_pipeline_accepts_polite_and_filler_phrases() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    download_result = pipeline.run_agent("please open downloads")
    finder_result = pipeline.run_agent("can you launch Finder")

    assert download_result["status"] == "ok"
    assert download_result["intent"] == "open_downloads"
    assert finder_result["status"] == "ok"
    assert finder_result["intent"] == "launch_finder"


def test_voice_pipeline_ignores_non_command_speech() -> None:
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


def test_voice_pipeline_dictation_fallback() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
        enable_dictation=True,
    )

    result = pipeline.process(transcript="The room is very quiet today")

    assert result["status"] == "ok"
    assert result["intent"] == "dictation"
    assert result["agent_response"]["action"] == "type_text"


def test_voice_pipeline_launches_arbitrary_apps() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    result = pipeline.run_agent("open Safari")
    assert result["status"] == "ok"
    assert result["intent"] == "launch_safari"
    assert result["verification"]["status"] == "verified"
    assert "Safari" in result["tts"]["text"]


def test_voice_pipeline_phase2_voice_actions() -> None:
    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=VoiceActivityDetector(threshold=0.0),
        stt=WhisperCppSTT(model_path="stub-model.gguf"),
        agent=MasterAgent(),
        verifier=ActionVerifier(),
        tts=SystemTTS(),
    )

    # 1. Close App Voice Command
    res_close = pipeline.run_agent("close Safari")
    assert res_close["status"] == "ok"
    assert res_close["intent"] == "close_safari"
    assert "Closed Safari" in res_close["tts"]["text"]

    # 2. Screenshot Voice Command
    res_sc = pipeline.run_agent("take a screenshot")
    assert res_sc["status"] == "ok"
    assert res_sc["intent"] == "capture_screenshot"
    assert "screenshot" in res_sc["tts"]["text"].lower()

    # 3. Reminder Voice Command
    res_rem = pipeline.run_agent("remind me in 5 minutes to submit report")
    assert res_rem["status"] == "ok"
    assert res_rem["intent"] == "create_reminder"
    assert "reminder" in res_rem["tts"]["text"].lower()

    # 4. Settings Deep Navigation Voice Command
    res_nav = pipeline.run_agent("open battery settings")
    assert res_nav["status"] == "ok"
    assert res_nav["intent"] == "open_setting_battery"
    assert "Battery" in res_nav["tts"]["text"]

    # 5. UI Element Click Voice Command
    res_click = pipeline.run_agent("click Save")
    assert res_click["status"] == "ok"
    assert res_click["intent"] == "click_element_save"
    assert "Save" in res_click["tts"]["text"]

    # 6. Menu Bar Open Voice Command
    res_menu = pipeline.run_agent("open File menu")
    assert res_menu["status"] == "ok"
    assert res_menu["intent"] == "open_menu_file"
    assert "File" in res_menu["tts"]["text"]

    # 7. Type and Search Voice Command (including typo and domain dot tolerance)
    res_type_search = pipeline.run_agent("type google .com and serach")
    assert res_type_search["status"] == "ok"
    assert res_type_search["intent"] == "type_and_search_google.com"
    assert "google.com" in res_type_search["tts"]["text"]

    # 8. Type Text Voice Command
    res_type = pipeline.run_agent("type Hello World")
    assert res_type["status"] == "ok"
    assert res_type["intent"] == "type_text_hello_world"
    assert "hello world" in res_type["tts"]["text"].lower()

    # 9. Web Search Voice Command
    res_search = pipeline.run_agent("search for open source AI")
    assert res_search["status"] == "ok"
    assert res_search["intent"] == "search_web_open_source_ai"
    assert "open source ai" in res_search["tts"]["text"].lower()

    # 10. Text Clearing & Deletion Commands
    res_clear = pipeline.run_agent("delete write text")
    assert res_clear["status"] == "ok"
    assert res_clear["intent"] == "clear_text"
    assert "cleared" in res_clear["tts"]["text"].lower()

    res_del_word = pipeline.run_agent("delete word")
    assert res_del_word["status"] == "ok"
    assert res_del_word["intent"] == "delete_word"

    res_del_line = pipeline.run_agent("delete line")
    assert res_del_line["status"] == "ok"
    assert res_del_line["intent"] == "delete_line"

    res_bs = pipeline.run_agent("backspace")
    assert res_bs["status"] == "ok"
    assert res_bs["intent"] == "backspace"






