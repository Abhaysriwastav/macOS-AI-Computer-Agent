from __future__ import annotations

from dataclasses import dataclass, field

try:
    import numpy as np
    import sounddevice as sd
except ModuleNotFoundError:  # pragma: no cover - handled gracefully in tests/runtime
    np = None
    sd = None


@dataclass(slots=True)
class AudioCapture:
    """Live microphone capture abstraction for offline speech processing."""

    sample_rate: int = 16000
    channels: int = 1
    chunk_size: int = 1024
    device_index: int | None = None
    _stream: object | None = field(default=None, init=False, repr=False)

    @staticmethod
    def _pick_input_device_index() -> int | None:
        if sd is None:
            return None

        try:
            devices = sd.query_devices()
        except Exception:
            return None

        if isinstance(devices, list):
            device_list = devices
        else:
            try:
                device_list = list(devices)
            except TypeError:
                return None

        # 1. First priority: Check if system default input device is valid and non-virtual
        try:
            default_device = sd.default.device
            default_input_idx = default_device[0] if isinstance(default_device, (list, tuple)) else default_device
            if default_input_idx is not None and default_input_idx >= 0 and default_input_idx < len(device_list):
                dev = device_list[default_input_idx]
                if isinstance(dev, dict):
                    name = str(dev.get("name", "")).lower()
                    if dev.get("max_input_channels", 0) > 0 and not any(v in name for v in ("blackhole", "loopback", "virtual", "aggregate")):
                        return default_input_idx
        except Exception:
            pass

        # 2. Second priority: Built-in / MacBook microphone
        preferred_names = (
            "built-in microphone",
            "built in microphone",
            "macbook pro microphone",
            "macbook air microphone",
            "macbook microphone",
            "internal microphone",
        )

        for index, device in enumerate(device_list):
            if not isinstance(device, dict):
                continue
            name = str(device.get("name", "")).lower()
            max_input_channels = device.get("max_input_channels")
            if max_input_channels in (None, 0):
                continue
            if any(token in name for token in ("blackhole", "loopback", "virtual", "aggregate")):
                continue
            if any(token in name for token in preferred_names):
                return index

        # 3. Third priority: Any generic microphone / input device (excluding remote/virtual)
        for index, device in enumerate(device_list):
            if not isinstance(device, dict):
                continue
            name = str(device.get("name", "")).lower()
            if device.get("max_input_channels", 0) == 0:
                continue
            if any(token in name for token in ("blackhole", "loopback", "virtual", "aggregate")):
                continue
            if any(token in name for token in ("microphone", "input", "mic")):
                return index

        # 4. Fallback to any device with input channels
        for index, device in enumerate(device_list):
            if isinstance(device, dict) and device.get("max_input_channels", 0) > 0:
                return index

        return None

    def capture_frame(self) -> list[float]:
        if sd is None or np is None:
            return [0.0 for _ in range(self.chunk_size)]

        try:
            if self.device_index is None:
                self.device_index = self._pick_input_device_index()

            if self._stream is None:
                self._stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    blocksize=self.chunk_size,
                    device=self.device_index,
                    dtype="float32",
                )
                self._stream.start()

            frame, _ = self._stream.read(self.chunk_size)
            if hasattr(frame, "ndim") and frame.ndim > 1:
                samples = frame.reshape(-1)
            elif hasattr(frame, "__iter__"):
                samples = np.asarray(frame, dtype=np.float32).reshape(-1)
            else:
                return [0.0 for _ in range(self.chunk_size)]

            if samples.size == 0:
                return [0.0 for _ in range(self.chunk_size)]
            return [float(sample) for sample in samples[: self.chunk_size]]
        except Exception:
            return [0.0 for _ in range(self.chunk_size)]

    def teardown_stream(self) -> None:
        """Safely stops and closes active CoreAudio input stream upon sleep or audio reset."""
        if self._stream is not None:
            try:
                if hasattr(self._stream, "stop"):
                    self._stream.stop()
                if hasattr(self._stream, "close"):
                    self._stream.close()
            except Exception:
                pass
            finally:
                self._stream = None
        self.device_index = None

    def reinitialize_stream(self) -> bool:
        """Re-discovers audio device and prepares a fresh input stream upon wake."""
        self.teardown_stream()
        self.device_index = self._pick_input_device_index()
        return True

    def capture_stream(self) -> list[list[float]]:
        return [self.capture_frame() for _ in range(3)]
