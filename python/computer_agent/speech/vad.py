from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class VoiceActivityDetector:
    """A lightweight VAD abstraction that ignores short noise spikes.

    It requires sustained energy across multiple consecutive frames before reporting
    voice activity, while also enforcing a stronger signal amplitude so room hum and
    other quiet background noise stay below the trigger threshold.
    """

    threshold: float = 0.015
    sample_rate: int = 16000
    frame_size: int = 1024
    min_sustained_frames: int = 3
    peak_to_rms_ratio: float = 1.5
    _active_frames: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.min_sustained_frames < 1:
            self.min_sustained_frames = 1

    def reset(self) -> None:
        self._active_frames = 0

    def _looks_like_speech(self, audio_samples: list[float]) -> bool:
        if not audio_samples:
            return False

        rms = (sum(sample * sample for sample in audio_samples) / len(audio_samples)) ** 0.5
        peak = max(abs(sample) for sample in audio_samples)
        if rms <= 0.0:
            return False

        peak_to_rms = peak / rms
        minimum_peak = max(self.threshold * 10.0, 0.06)
        return peak_to_rms >= self.peak_to_rms_ratio or peak >= minimum_peak

    def detect(self, audio_samples: list[float] | None) -> bool:
        if not audio_samples:
            self.reset()
            return False

        rms = (sum(sample * sample for sample in audio_samples) / len(audio_samples)) ** 0.5
        if rms > self.threshold and self._looks_like_speech(audio_samples):
            self._active_frames += 1
            return self._active_frames >= self.min_sustained_frames

        self.reset()
        return False
