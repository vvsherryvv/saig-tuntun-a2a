"""Optional local offline ASR powered by sherpa-onnx + SenseVoice (16kHz mono PCM WAV)."""
from __future__ import annotations

import io
import os
import threading
import wave
from pathlib import Path
from typing import Any

from core.llm_client import load_dotenv

_lock = threading.Lock()
_recognizer: Any = None
_loaded_dir: str | None = None


def resolve_model_dir() -> Path | None:
    load_dotenv()
    raw = os.getenv("SAIG_SENSEVOICE_DIR", "").strip()
    candidates = [Path(raw)] if raw else []
    candidates.append(Path(__file__).resolve().parent.parent / "models" / "sense-voice")
    for folder in candidates:
        if (folder / "model.int8.onnx").is_file() and (folder / "tokens.txt").is_file():
            return folder
    return None


def voice_status() -> dict[str, Any]:
    model_dir = resolve_model_dir()
    try:
        import numpy  # noqa: F401
        import sherpa_onnx  # noqa: F401
        pkg_ok = True
    except Exception:
        pkg_ok = False
    return {
        "available": bool(pkg_ok and model_dir),
        "packages_ok": pkg_ok,
        "model_ready": bool(model_dir),
        "hint": "已就绪（离线 SenseVoice）" if (pkg_ok and model_dir) else "未配置离线模型，可设置 SAIG_SENSEVOICE_DIR 或直接使用文字/浏览器语音输入",
    }


def _get_recognizer() -> Any:
    global _recognizer, _loaded_dir
    model_dir = resolve_model_dir()
    if not model_dir:
        raise RuntimeError("未找到 SenseVoice 模型文件（需包含 model.int8.onnx 与 tokens.txt）")
    with _lock:
        if _recognizer is not None and _loaded_dir == str(model_dir):
            return _recognizer
        import sherpa_onnx

        _recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(model_dir / "model.int8.onnx"),
            tokens=str(model_dir / "tokens.txt"),
            num_threads=2,
            use_itn=True,
        )
        _loaded_dir = str(model_dir)
        return _recognizer


def transcribe_wav_bytes(wav_bytes: bytes) -> str:
    """Decode PCM WAV bytes (mono/stereo, 16-bit) and transcribe with local SenseVoice."""
    import numpy as np

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    if sampwidth != 2:
        raise ValueError("仅支持 16-bit PCM WAV 录音")
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if audio.size == 0:
        return ""
    recognizer = _get_recognizer()
    stream = recognizer.create_stream()
    stream.accept_waveform(sample_rate, audio)
    recognizer.decode_stream(stream)
    return (stream.result.text or "").strip()
