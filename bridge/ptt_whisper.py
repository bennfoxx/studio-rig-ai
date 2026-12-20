"""Local Push-to-Talk speech-to-text detection and Whisper transcription helpers."""

from __future__ import annotations

import importlib
import importlib.util
import io
import json
import math
import mimetypes
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

_INSTALL_HINT = (
    "No local Whisper backend installed. On M1 Mac Mini run: "
    "pip install mlx-whisper (or install whisper.cpp / faster-whisper / openai-whisper)."
)

_AFCONVERT_EXTS = {".wav", ".aif", ".aiff", ".m4a", ".mp4", ".caf", ".aac"}


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def detect_stt_backends() -> dict[str, Any]:
    """Probe available local Whisper STT backends and audio conversion tools."""
    has_mlx = _module_available("mlx_whisper")
    has_faster = _module_available("faster_whisper")
    has_openai = _module_available("whisper")

    env_cpp_bin = os.environ.get("WHISPER_CPP_BIN") or ""
    cpp_bin = (
        env_cpp_bin
        if env_cpp_bin and Path(env_cpp_bin).is_file() and os.access(env_cpp_bin, os.X_OK)
        else (shutil.which("whisper-cli") or shutil.which("whisper-cpp"))
    )
    cpp_model = os.environ.get("WHISPER_CPP_MODEL") or None
    cpp_model_exists = bool(cpp_model and Path(cpp_model).is_file())
    has_cpp = bool(cpp_bin)

    ffmpeg_bin = shutil.which("ffmpeg")
    afconvert_bin = shutil.which("afconvert")

    preferred: str | None = None
    if has_mlx:
        preferred = "mlx_whisper"
    elif has_cpp and cpp_model_exists:
        preferred = "whisper_cpp"
    elif has_faster:
        preferred = "faster_whisper"
    elif has_openai:
        preferred = "openai_whisper"

    audio_converter = "ffmpeg" if ffmpeg_bin else ("afconvert" if afconvert_bin else None)

    return {
        "mlx_whisper": has_mlx,
        "whisper_cpp": has_cpp,
        "whisper_cpp_bin": cpp_bin,
        "whisper_cpp_model": cpp_model,
        "whisper_cpp_model_exists": cpp_model_exists,
        "faster_whisper": has_faster,
        "openai_whisper": has_openai,
        "ffmpeg": bool(ffmpeg_bin),
        "ffmpeg_bin": ffmpeg_bin,
        "afconvert": bool(afconvert_bin),
        "afconvert_bin": afconvert_bin,
        "audio_converter": audio_converter,
        "preferred_backend": preferred,
        "install_hint": None if preferred else _INSTALL_HINT,
    }


def _guess_extension(mime_type: str) -> str:
    clean_mime = (mime_type or "").split(";", 1)[0].strip().lower()
    explicit = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/wave": ".wav",
        "audio/mp4": ".m4a",
        "audio/x-m4a": ".m4a",
        "audio/mpeg": ".mp3",
        "audio/aiff": ".aiff",
        "audio/x-aiff": ".aiff",
        "audio/flac": ".flac",
    }
    if clean_mime in explicit:
        return explicit[clean_mime]
    guessed = mimetypes.guess_extension(clean_mime) if clean_mime else None
    return guessed or ".bin"


def _is_16k_mono_pcm16_wav(audio_bytes: bytes) -> bool:
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            return (
                wf.getcomptype() == "NONE"
                and wf.getnchannels() == 1
                and wf.getsampwidth() == 2
                and wf.getframerate() == 16000
                and wf.getnframes() > 0
            )
    except (wave.Error, EOFError, ValueError):
        return False


def _normalize_to_wav16k(
    audio_bytes: bytes,
    in_path: Path,
    out_wav: Path,
    ext: str,
    backends: dict[str, Any],
) -> tuple[bool, str | None]:
    if _is_16k_mono_pcm16_wav(audio_bytes):
        out_wav.write_bytes(audio_bytes)
        return True, None

    if backends["ffmpeg"] and backends["ffmpeg_bin"]:
        cmd = [
            backends["ffmpeg_bin"],
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(in_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-sample_fmt",
            "s16",
            str(out_wav),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"ffmpeg conversion failed: {exc}"
        if proc.returncode != 0 or not out_wav.is_file():
            detail = (proc.stderr or "").strip() or f"exit code {proc.returncode}"
            return False, f"ffmpeg conversion failed: {detail}"
        return True, None

    if backends["afconvert"] and backends["afconvert_bin"] and ext in _AFCONVERT_EXTS:
        cmd = [
            backends["afconvert_bin"],
            "-f",
            "WAVE",
            "-d",
            "LEI16@16000",
            "-c",
            "1",
            str(in_path),
            str(out_wav),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"afconvert conversion failed: {exc}"
        if proc.returncode != 0 or not out_wav.is_file():
            detail = (proc.stderr or "").strip() or f"exit code {proc.returncode}"
            return False, f"afconvert conversion failed: {detail}"
        return True, None

    return (
        False,
        f"Cannot convert {ext} audio to 16 kHz mono WAV without ffmpeg "
        "(install via: brew install ffmpeg).",
    )


_MIN_DBFS = -96.0
_VIRTUAL_AUDIO_MARKERS = (
    "blackhole",
    "soundflower",
    "loopback",
    "vb-cable",
    "aggregate",
    "teams audio",
    "zoom audio",
    "krisp",
    "webex",
)


def compute_wav_levels(wav_bytes: bytes) -> dict[str, float]:
    """Return RMS and peak levels in dBFS for 16-bit PCM WAV bytes (silence floor -96.0 dBFS)."""
    if not wav_bytes:
        return {"rms_dbfs": _MIN_DBFS, "peak_dbfs": _MIN_DBFS}
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            if wf.getcomptype() != "NONE" or wf.getsampwidth() != 2:
                return {"rms_dbfs": _MIN_DBFS, "peak_dbfs": _MIN_DBFS}
            channels = wf.getnchannels()
            n_frames = wf.getnframes()
            if channels < 1 or n_frames < 1:
                return {"rms_dbfs": _MIN_DBFS, "peak_dbfs": _MIN_DBFS}
            raw = wf.readframes(n_frames)
    except (wave.Error, EOFError, ValueError):
        return {"rms_dbfs": _MIN_DBFS, "peak_dbfs": _MIN_DBFS}

    expected = n_frames * channels * 2
    if len(raw) < expected:
        n_samples = len(raw) // 2
        if n_samples == 0:
            return {"rms_dbfs": _MIN_DBFS, "peak_dbfs": _MIN_DBFS}
        ints = struct.unpack(f"<{n_samples}h", raw[: n_samples * 2])
    else:
        ints = struct.unpack(f"<{n_frames * channels}h", raw[:expected])

    inv = 1.0 / 32768.0
    sum_sq = 0.0
    peak = 0.0
    if channels == 1:
        count = len(ints)
        for v in ints:
            s = v * inv
            a = abs(s)
            if a > peak:
                peak = a
            sum_sq += s * s
    else:
        count = len(ints) // channels
        if count == 0:
            return {"rms_dbfs": _MIN_DBFS, "peak_dbfs": _MIN_DBFS}
        inv_ch = inv / channels
        for i in range(0, count * channels, channels):
            s = sum(ints[i : i + channels]) * inv_ch
            a = abs(s)
            if a > peak:
                peak = a
            sum_sq += s * s

    rms = math.sqrt(sum_sq / count)
    rms_dbfs = _MIN_DBFS if rms <= 1e-12 else max(_MIN_DBFS, 20.0 * math.log10(rms))
    peak_dbfs = _MIN_DBFS if peak <= 1e-12 else max(_MIN_DBFS, 20.0 * math.log10(peak))
    return {"rms_dbfs": round(rms_dbfs, 2), "peak_dbfs": round(peak_dbfs, 2)}


def _recommend_ptt_device(devices: list[dict[str, Any]]) -> str | None:
    """Prefer a dedicated non-mixer USB mic/interface over built-in mics and Model 12."""
    candidates = [d for d in devices if not d["is_mixer"] and not d.get("is_virtual", False)]
    if not candidates:
        candidates = [d for d in devices if not d["is_mixer"]]
    if not candidates:
        return None

    def _rank(dev: dict[str, Any]) -> tuple[int, int]:
        low = dev["name"].lower()
        is_usb = "usb" in low
        is_builtin = any(k in low for k in ("macbook", "built-in", "imac", "mac mini", "iphone"))
        is_dock = any(k in low for k in ("thunderbolt", "dock", "display audio"))
        if is_usb and not is_builtin:
            return (0, 0 if dev.get("is_default") else 1)
        if not is_builtin and not is_dock:
            return (1, 0 if dev.get("is_default") else 1)
        if is_dock:
            return (2, 0 if dev.get("is_default") else 1)
        return (3, 0 if dev.get("is_default") else 1)

    return min(candidates, key=_rank)["name"]


def list_audio_input_devices(timeout: float = 5.0) -> dict[str, Any]:
    """List host audio input devices, flagging TASCAM Model 12 so PTT prefers an isolated mic."""
    devices: list[dict[str, Any]] = []
    source = "none"
    error: str | None = None

    sp_bin = shutil.which("system_profiler")
    if sp_bin:
        try:
            proc = subprocess.run(
                [sp_bin, "SPAudioDataType", "-json"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout)
                stack = list(data.get("SPAudioDataType") or [])
                while stack:
                    item = stack.pop(0)
                    if not isinstance(item, dict):
                        continue
                    nested = item.get("_items")
                    if isinstance(nested, list):
                        stack.extend(nested)
                    in_ch = item.get("coreaudio_device_input")
                    has_input = (isinstance(in_ch, int) and in_ch > 0) or bool(item.get("coreaudio_input_source"))
                    name = str(item.get("_name") or "").strip()
                    if has_input and name:
                        low = name.lower()
                        devices.append(
                            {
                                "name": name,
                                "input_channels": int(in_ch) if isinstance(in_ch, int) else 1,
                                "is_mixer": "model 12" in low,
                                "is_virtual": any(m in low for m in _VIRTUAL_AUDIO_MARKERS),
                                "is_default": str(item.get("coreaudio_default_audio_input_device", "")).lower() == "spaudio_yes",
                            }
                        )
                if devices:
                    source = "system_profiler"
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
            error = str(exc)

    if not devices:
        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin:
            try:
                proc = subprocess.run(
                    [ffmpeg_bin, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
                in_audio = False
                for line in (proc.stderr or "").splitlines():
                    if "AVFoundation audio devices:" in line:
                        in_audio = True
                        continue
                    if "AVFoundation video devices:" in line:
                        in_audio = False
                        continue
                    if in_audio:
                        m = re.search(r"\[\d+\]\s+(.+)$", line.strip())
                        if m:
                            name = m.group(1).strip()
                            low = name.lower()
                            devices.append(
                                {
                                    "name": name,
                                    "input_channels": 1,
                                    "is_mixer": "model 12" in low,
                                    "is_virtual": any(mk in low for mk in _VIRTUAL_AUDIO_MARKERS),
                                    "is_default": False,
                                }
                            )
                if devices:
                    source = "ffmpeg_avfoundation"
                    error = None
            except (OSError, subprocess.SubprocessError) as exc:
                error = str(exc)

    return {
        "ok": bool(devices) or error is None,
        "source": source,
        "devices": devices,
        "recommended_ptt_device": _recommend_ptt_device(devices),
        "error": error,
    }


def _run_mlx_whisper(wav_path: Path, model_hint: str | None) -> str:
    mlx_whisper = importlib.import_module("mlx_whisper")
    model = model_hint or os.environ.get("MLX_WHISPER_MODEL", "mlx-community/whisper-small-mlx")
    result = mlx_whisper.transcribe(str(wav_path), path_or_hf_repo=model)
    return str(result.get("text", "")).strip()


def _run_whisper_cpp(wav_path: Path, backends: dict[str, Any]) -> str:
    cmd = [
        backends["whisper_cpp_bin"],
        "-m",
        backends["whisper_cpp_model"],
        "-f",
        str(wav_path),
        "-nt",
        "--no-prints",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"whisper.cpp failed: {detail}")
    return (proc.stdout or "").strip()


def _run_faster_whisper(wav_path: Path, model_hint: str | None) -> str:
    fw = importlib.import_module("faster_whisper")
    model_name = model_hint or os.environ.get("FASTER_WHISPER_MODEL", "small.en")
    model = fw.WhisperModel(model_name, device="auto", compute_type="int8")
    segments, _ = model.transcribe(str(wav_path))
    return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()


def _run_openai_whisper(wav_path: Path, model_hint: str | None) -> str:
    whisper = importlib.import_module("whisper")
    model_name = model_hint or os.environ.get("OPENAI_WHISPER_MODEL", "small.en")
    model = whisper.load_model(model_name)
    result = model.transcribe(str(wav_path))
    return str(result.get("text", "")).strip()


def transcribe_audio_bytes(
    audio_bytes: bytes,
    mime_type: str = "audio/webm",
    model_hint: str | None = None,
) -> dict[str, Any]:
    """Normalize audio bytes to 16 kHz mono WAV and transcribe with the best local Whisper backend."""
    t0 = time.monotonic()

    if not audio_bytes:
        return {
            "ok": False,
            "text": "",
            "backend": "none",
            "latency_ms": 0,
            "error": "Empty audio payload.",
        }

    backends = detect_stt_backends()
    preferred = backends["preferred_backend"]
    if not preferred:
        detail = _INSTALL_HINT
        if backends["whisper_cpp"] and not backends["whisper_cpp_model_exists"]:
            detail = (
                "whisper.cpp binary found, but WHISPER_CPP_MODEL is unset or missing. "
                "Export WHISPER_CPP_MODEL=/path/to/ggml-small.en.bin, or run: pip install mlx-whisper."
            )
        return {
            "ok": False,
            "text": "",
            "backend": "none",
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "error": detail,
        }

    ext = _guess_extension(mime_type)
    tmpdir = tempfile.mkdtemp(prefix="studio_rig_stt_")
    try:
        in_path = Path(tmpdir) / f"input{ext}"
        wav_path = Path(tmpdir) / "normalized.wav"
        in_path.write_bytes(audio_bytes)

        norm_ok, norm_err = _normalize_to_wav16k(audio_bytes, in_path, wav_path, ext, backends)
        if not norm_ok:
            return {
                "ok": False,
                "text": "",
                "backend": preferred,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "error": norm_err,
            }

        if preferred == "mlx_whisper":
            text = _run_mlx_whisper(wav_path, model_hint)
        elif preferred == "whisper_cpp":
            text = _run_whisper_cpp(wav_path, backends)
        elif preferred == "faster_whisper":
            text = _run_faster_whisper(wav_path, model_hint)
        elif preferred == "openai_whisper":
            text = _run_openai_whisper(wav_path, model_hint)
        else:
            raise RuntimeError(f"Unexpected STT backend: {preferred}")

        return {
            "ok": True,
            "text": text,
            "backend": preferred,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "error": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "text": "",
            "backend": preferred,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "error": str(exc),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
