from computer_agent.speech.audio_capture import AudioCapture
from computer_agent.speech.stt import WhisperCppSTT
from computer_agent.speech.tts import OfflineTTS, SystemTTS
from computer_agent.speech.vad import VoiceActivityDetector


def test_speech_components_are_available() -> None:
    capture = AudioCapture(sample_rate=16000, channels=1, chunk_size=1024)
    vad = VoiceActivityDetector(threshold=0.35)
    stt = WhisperCppSTT(model_path="/tmp/whisper-model.bin")
    tts = SystemTTS()

    assert capture.sample_rate == 16000
    assert vad.threshold == 0.35
    assert stt.model_path == "/tmp/whisper-model.bin"
    assert isinstance(tts, OfflineTTS)


def test_whisper_command_uses_model_path() -> None:
    stt = WhisperCppSTT(model_path="/tmp/whisper-model.bin", binary_path="/usr/local/bin/whisper")
    cmd = stt.build_command("/tmp/input.wav")

    assert cmd[0] == "/usr/local/bin/whisper"
    assert "--model" in cmd
    assert "/tmp/whisper-model.bin" in cmd
    assert "/tmp/input.wav" in cmd


def test_whisper_defaults_to_real_base_model() -> None:
    stt = WhisperCppSTT()
    assert stt.model_path == "base"


def test_tts_interrupt_stops_playback() -> None:
    tts = SystemTTS()
    tts.start("hello world")
    tts.interrupt()

    assert tts.is_playing is False


def test_whisper_transcribe_returns_real_text_from_wav(tmp_path, monkeypatch) -> None:
    wav_path = tmp_path / "sample.wav"
    wav_path.write_bytes(b"stub")

    class FakeModel:
        def transcribe(self, audio_path: str, fp16: bool = False, language: str | None = None) -> dict[str, str]:
            assert audio_path == str(wav_path)
            assert fp16 is False
            return {"text": "Open Downloads"}

    import sys

    fake_whisper = type("FakeWhisperModule", (), {"load_model": staticmethod(lambda model_name: FakeModel())})
    monkeypatch.setitem(sys.modules, "whisper", fake_whisper)

    stt = WhisperCppSTT(model_path="/tmp/fake-model.bin", binary_path="/nonexistent/whisper")
    result = stt.transcribe(str(wav_path))

    assert result["text"] == "Open Downloads"


def test_vad_requires_sustained_energy_before_triggering() -> None:
    vad = VoiceActivityDetector(threshold=0.01, min_sustained_frames=3)

    assert vad.detect([0.2] * 1024) is False
    assert vad.detect([0.2] * 1024) is False
    assert vad.detect([0.2] * 1024) is True

    vad = VoiceActivityDetector(threshold=0.01, min_sustained_frames=3)
    assert vad.detect([0.2] * 1024) is False
    assert vad.detect([0.0] * 1024) is False
    assert vad.detect([0.0] * 1024) is False


def test_vad_rejects_flat_background_noise_but_accepts_speech_like_energy() -> None:
    vad = VoiceActivityDetector(threshold=0.015, min_sustained_frames=2)

    assert vad.detect([0.015] * 1024) is False

    speech_like = [0.0] * 128 + [0.22] * 768 + [0.0] * 128
    assert vad.detect(speech_like) is False
    assert vad.detect(speech_like) is True
