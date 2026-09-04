from __future__ import annotations

import os
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class WhisperCppSTT:
    """A local Whisper.cpp-backed adapter for offline speech-to-text."""

    model_path: str = "base"
    binary_path: str = "/usr/local/bin/whisper"
    language: str | None = None
    _cached_model: Any = None

    def build_command(self, audio_path: str) -> list[str]:
        cmd = [self.binary_path, "--model", self.model_path, audio_path]
        if self.language:
            cmd.extend(["--language", self.language])
        return cmd

    @staticmethod
    def _write_wav(samples: list[float], audio_path: str, sample_rate: int = 16000) -> str:
        path = Path(audio_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            for sample in samples:
                value = max(-1.0, min(1.0, float(sample)))
                pcm = int(round(value * 32767.0))
                pcm = max(-32768, min(32767, pcm))
                wav_file.writeframes(pcm.to_bytes(2, byteorder="little", signed=True))

        return str(path)

    @staticmethod
    def _extract_cli_text(stdout: str, stderr: str) -> str:
        for candidate in [stdout, stderr]:
            if not candidate:
                continue
            lines = [line.strip() for line in candidate.splitlines() if line.strip()]
            for line in reversed(lines):
                if line and not line.startswith("[") and not line.lower().startswith("error:"):
                    return line
        return ""

    def transcribe(self, audio_path: str) -> dict[str, Any]:
        path = Path(audio_path)
        if not path.exists():
            return {"text": "", "audio_path": audio_path, "language": self.language, "model": self.model_path}

        if os.path.exists(self.binary_path) and os.access(self.binary_path, os.X_OK):
            cmd = self.build_command(str(path))
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if proc.returncode == 0 and proc.stdout:
                    text = self._extract_cli_text(proc.stdout, "").strip()
                    if text:
                        return {"text": text, "audio_path": str(path), "language": self.language, "model": self.model_path}
            except OSError:
                pass

        try:
            import whisper
            if self._cached_model is None:
                self._cached_model = whisper.load_model(self.model_path)
            result = self._cached_model.transcribe(str(path), fp16=False, language=self.language)
            text = str(result.get("text", "")).strip()
            if text:
                return {"text": text, "audio_path": str(path), "language": self.language, "model": self.model_path}
        except Exception:
            pass

        return {"text": "", "audio_path": str(path), "language": self.language, "model": self.model_path}

