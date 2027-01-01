"""Pure-Python beatbox / doumbek WAV onset detector, drum classifier, and AbletonOSC clip builder."""

from __future__ import annotations

import io
import math
import random
import struct
import wave
from typing import Any

DRUM_PITCH_KICK = 36   # C1
DRUM_PITCH_SNARE = 38  # D1
DRUM_PITCH_HAT = 42    # F#1

_PITCH_TO_NAME = {
    DRUM_PITCH_KICK: "kick",
    DRUM_PITCH_SNARE: "snare",
    DRUM_PITCH_HAT: "hat",
}


def synthesize_test_beat_wav(
    bpm: float = 120.0,
    bars: int = 1,
    sample_rate: int = 16000,
) -> bytes:
    """Generate a deterministic 16-bit mono WAV containing kick/snare/hat hits on known beats."""
    if bpm <= 0:
        raise ValueError(f"bpm must be positive, got {bpm}")
    if bars < 1:
        raise ValueError(f"bars must be >= 1, got {bars}")
    if sample_rate < 8000:
        raise ValueError(f"sample_rate must be >= 8000, got {sample_rate}")

    beats_total = bars * 4
    total_samples = int(round((beats_total * 60.0 / bpm) * sample_rate))
    buf = [0.0] * total_samples
    rng = random.Random(42)

    def _add_kick(start: int) -> None:
        length = min(int(sample_rate * 0.14), total_samples - start)
        phase = 0.0
        for i in range(length):
            t = i / sample_rate
            freq = 55.0 + 45.0 * math.exp(-t * 28.0)  # sweeps ~100 Hz -> 55 Hz (~75 Hz body)
            phase += 2.0 * math.pi * freq / sample_rate
            env = math.exp(-t * 22.0) * (1.0 - math.exp(-t * 600.0))
            buf[start + i] += 0.95 * env * math.sin(phase)

    def _add_snare(start: int) -> None:
        length = min(int(sample_rate * 0.11), total_samples - start)
        lp = 0.0
        prev_lp = 0.0
        for i in range(length):
            t = i / sample_rate
            env = math.exp(-t * 30.0) * (1.0 - math.exp(-t * 900.0))
            tone = math.sin(2.0 * math.pi * 600.0 * t)
            # Mid-band noise: low-pass then mild high-pass difference
            raw_noise = rng.uniform(-1.0, 1.0)
            lp = 0.65 * lp + 0.35 * raw_noise
            band_noise = lp - 0.55 * prev_lp
            prev_lp = lp
            buf[start + i] += 0.72 * env * (0.65 * tone + 0.55 * band_noise)

    def _add_hat(start: int) -> None:
        length = min(int(sample_rate * 0.055), total_samples - start)
        prev_noise = 0.0
        for i in range(length):
            t = i / sample_rate
            env = math.exp(-t * 65.0) * (1.0 - math.exp(-t * 1400.0))
            raw_noise = rng.uniform(-1.0, 1.0)
            hp_noise = raw_noise - prev_noise
            prev_noise = raw_noise
            metallic = math.sin(2.0 * math.pi * 5000.0 * t)
            buf[start + i] += 0.45 * env * (0.55 * metallic + 0.65 * hp_noise)

    for bar in range(bars):
        base = bar * 4.0
        events = (
            (base + 0.0, _add_kick),
            (base + 0.5, _add_hat),
            (base + 1.0, _add_snare),
            (base + 1.5, _add_hat),
            (base + 2.0, _add_kick),
            (base + 2.5, _add_hat),
            (base + 3.0, _add_snare),
            (base + 3.5, _add_hat),
        )
        for beat, fn in events:
            idx = int(round((beat * 60.0 / bpm) * sample_rate))
            if 0 <= idx < total_samples:
                fn(idx)

    peak = max((abs(x) for x in buf), default=0.0)
    scale = (0.88 / peak) if peak > 1e-6 else 1.0
    pcm = [max(-32767, min(32767, int(round(x * scale * 32767.0)))) for x in buf]

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return out.getvalue()


def _parse_pcm16_wav(wav_bytes: bytes) -> tuple[list[float], int]:
    """Decode 16-bit PCM WAV bytes into normalized mono float samples in [-1, 1]."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        if wf.getcomptype() != "NONE":
            raise ValueError(f"Unsupported WAV compression type: {wf.getcomptype()}")
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        if sampwidth != 2:
            raise ValueError(f"Only 16-bit PCM WAV is supported (got {sampwidth * 8}-bit)")
        if channels < 1 or n_frames < 1:
            raise ValueError("WAV file contains no audio frames")
        raw = wf.readframes(n_frames)

    expected = n_frames * channels * 2
    if len(raw) < expected:
        raise ValueError("Truncated WAV frame data")

    ints = struct.unpack(f"<{n_frames * channels}h", raw[:expected])
    inv = 1.0 / 32768.0
    if channels == 1:
        samples = [v * inv for v in ints]
    else:
        samples = [
            sum(ints[i : i + channels]) * (inv / channels)
            for i in range(0, len(ints), channels)
        ]
    return samples, sample_rate


def _detect_onsets(samples: list[float], sample_rate: int) -> list[tuple[int, float]]:
    """Return list of (sample_index, onset_window_rms) for detected percussive onsets."""
    frame_len = max(64, int(round(sample_rate * 0.010)))
    hop_len = max(32, frame_len // 2)
    if len(samples) < frame_len:
        return []

    energies: list[float] = []
    for start in range(0, len(samples) - frame_len + 1, hop_len):
        end = start + frame_len
        acc = 0.0
        for s in samples[start:end]:
            acc += s * s
        energies.append(math.sqrt(acc / frame_len))

    if not energies:
        return []

    peak_rms = max(energies)
    if peak_rms < 1e-4:
        return []

    # Log-compressed energy flux catches quiet hi-hats alongside loud kicks.
    # Compare frame 0 against silence so hits starting right at t=0.0 are detected.
    compressed = [math.log1p(25.0 * e) for e in energies]
    flux = [compressed[0]]
    for i in range(1, len(compressed)):
        diff = compressed[i] - compressed[i - 1]
        flux.append(diff if diff > 0.0 else 0.0)

    peak_flux = max(flux)
    if peak_flux < 1e-4:
        return []

    hop_sec = hop_len / sample_rate
    refractory_frames = max(1, int(round(0.070 / hop_sec)))
    local_half = max(4, int(round(0.250 / hop_sec)))
    min_rms = max(0.008, peak_rms * 0.08)
    min_flux = max(0.08, peak_flux * 0.14)

    onsets: list[tuple[int, float]] = []
    i = 0
    n_frames = len(flux)
    while i < n_frames:
        lo = max(0, i - local_half)
        hi = min(n_frames, i + local_half + 1)
        local_mean = sum(flux[lo:hi]) / max(1, hi - lo)
        thr = max(min_flux, local_mean * 1.8)

        if flux[i] >= thr and energies[i] >= min_rms:
            # Find the peak of this local rise inside a brief attack window (~20 ms).
            attack_end = min(n_frames, i + max(2, int(round(0.020 / hop_sec))))
            peak_idx = max(range(i, attack_end), key=lambda k: energies[k])

            # Step slightly back to the start of the rising slope for tighter quantization.
            onset_frame = i
            while onset_frame > 0 and flux[onset_frame - 1] > thr * 0.35:
                onset_frame -= 1

            sample_idx = onset_frame * hop_len
            win_end = min(len(samples), peak_idx * hop_len + int(round(sample_rate * 0.045)))
            win_start = min(sample_idx, win_end)
            win = samples[win_start:win_end]
            rms = math.sqrt(sum(s * s for s in win) / max(1, len(win)))
            onsets.append((sample_idx, rms))
            i = max(peak_idx, onset_frame) + refractory_frames
        else:
            i += 1

    return onsets


def _classify_onset(samples: list[float], start_idx: int, sample_rate: int) -> int:
    """Classify a percussive onset window into Kick (36), Snare (38), or Closed Hat (42)."""
    win_len = min(len(samples) - start_idx, max(128, int(round(sample_rate * 0.050))))
    if win_len <= 2:
        return DRUM_PITCH_HAT

    dt = 1.0 / sample_rate
    # Cascaded 2-pole RC low-pass filters at 220 Hz and 2200 Hz (~12 dB/oct roll-off)
    rc_low = 1.0 / (2.0 * math.pi * 220.0)
    a_low = dt / (rc_low + dt)
    rc_high = 1.0 / (2.0 * math.pi * 2200.0)
    a_high = dt / (rc_high + dt)

    lp1_a = lp1_b = 0.0
    lp2_a = lp2_b = 0.0
    e_low = e_mid = e_high = 0.0
    zero_crossings = 0
    prev_x = samples[start_idx]

    for x in samples[start_idx : start_idx + win_len]:
        if (x >= 0.0 > prev_x) or (x < 0.0 <= prev_x):
            zero_crossings += 1
        prev_x = x

        lp1_a += a_low * (x - lp1_a)
        lp1_b += a_low * (lp1_a - lp1_b)

        lp2_a += a_high * (x - lp2_a)
        lp2_b += a_high * (lp2_a - lp2_b)

        low_band = lp1_b
        mid_band = lp2_b - lp1_b
        high_band = x - lp2_b

        e_low += low_band * low_band
        e_mid += mid_band * mid_band
        e_high += high_band * high_band

    total = e_low + e_mid + e_high + 1e-12
    r_low = e_low / total
    r_high = e_high / total
    zcr = zero_crossings / win_len

    if r_low >= 0.45 and zcr < 0.12:
        return DRUM_PITCH_KICK
    if r_high >= 0.45 or zcr >= 0.24:
        return DRUM_PITCH_HAT
    return DRUM_PITCH_SNARE


def build_ableton_drum_clip_messages(
    notes: list[dict[str, Any]],
    bars: int,
    track_idx: int = 8,
    clip_slot: int = 0,
) -> list[dict[str, Any]]:
    """Build AbletonOSC create_clip, add/notes, and fire messages for a Drum Rack clip."""
    clip_length = float(bars * 4)
    messages: list[dict[str, Any]] = [
        {
            "address": "/live/clip_slot/create_clip",
            "args": [int(track_idx), int(clip_slot), clip_length],
        }
    ]
    if notes:
        note_args: list[int | float] = [int(track_idx), int(clip_slot)]
        for note in notes:
            note_args.extend(
                [
                    int(note["pitch"]),
                    float(note["start_beat"]),
                    float(note["duration"]),
                    int(note["velocity"]),
                    int(note.get("mute", 0)),
                ]
            )
        messages.append({"address": "/live/clip/add/notes", "args": note_args})

    messages.append(
        {
            "address": "/live/clip_slot/fire",
            "args": [int(track_idx), int(clip_slot)],
        }
    )
    return messages


def wav_to_drum_notes(
    wav_bytes: bytes,
    bpm: float = 120.0,
    bars: int = 2,
    grid: int = 16,
    track_idx: int = 8,
    clip_slot: int = 0,
) -> dict[str, Any]:
    """Detect and classify percussive hits from 16-bit PCM WAV into quantized Drum Rack notes."""
    if bpm <= 0:
        return {
            "ok": False,
            "bpm": float(bpm),
            "bars": int(bars),
            "onset_count": 0,
            "notes": [],
            "osc_messages": [],
            "error": f"bpm must be positive, got {bpm}",
        }
    if bars < 1 or grid < 1:
        return {
            "ok": False,
            "bpm": float(bpm),
            "bars": int(bars),
            "onset_count": 0,
            "notes": [],
            "osc_messages": [],
            "error": "bars and grid must be >= 1",
        }
    if not wav_bytes:
        return {
            "ok": False,
            "bpm": float(bpm),
            "bars": int(bars),
            "onset_count": 0,
            "notes": [],
            "osc_messages": [],
            "error": "Empty WAV payload",
        }

    try:
        samples, sample_rate = _parse_pcm16_wav(wav_bytes)
    except (wave.Error, EOFError, ValueError, struct.error) as exc:
        return {
            "ok": False,
            "bpm": float(bpm),
            "bars": int(bars),
            "onset_count": 0,
            "notes": [],
            "osc_messages": [],
            "error": str(exc),
        }

    raw_onsets = _detect_onsets(samples, sample_rate)
    if not raw_onsets:
        return {
            "ok": True,
            "bpm": float(bpm),
            "bars": int(bars),
            "onset_count": 0,
            "notes": [],
            "osc_messages": build_ableton_drum_clip_messages([], bars, track_idx=track_idx, clip_slot=clip_slot),
            "error": None,
        }

    max_rms = max(rms for _, rms in raw_onsets) or 1.0
    beats_per_sec = bpm / 60.0
    step_beats = 4.0 / grid
    total_steps = bars * grid
    duration = round(step_beats * 0.9, 4)

    dedup: dict[tuple[int, int], dict[str, Any]] = {}
    for sample_idx, rms in raw_onsets:
        beat = (sample_idx / sample_rate) * beats_per_sec
        step_idx = int(round(beat / step_beats))
        if step_idx < 0 or step_idx >= total_steps:
            continue
        pitch = _classify_onset(samples, sample_idx, sample_rate)
        vel = max(45, min(124, int(round(45.0 + 79.0 * min(1.0, rms / max_rms)))))
        start_beat = round(step_idx * step_beats, 4)

        key = (pitch, step_idx)
        existing = dedup.get(key)
        if existing is None or vel > existing["velocity"]:
            dedup[key] = {
                "pitch": pitch,
                "drum": _PITCH_TO_NAME[pitch],
                "start_beat": start_beat,
                "duration": duration,
                "velocity": vel,
                "mute": 0,
            }

    notes = sorted(dedup.values(), key=lambda n: (n["start_beat"], n["pitch"]))
    osc_messages = build_ableton_drum_clip_messages(
        notes,
        bars=bars,
        track_idx=track_idx,
        clip_slot=clip_slot,
    )

    return {
        "ok": True,
        "bpm": float(bpm),
        "bars": int(bars),
        "onset_count": len(notes),
        "notes": notes,
        "osc_messages": osc_messages,
        "error": None,
    }


def notes_to_osc_clip(
    notes: list[dict[str, Any]],
    bpm: float = 120.0,
    bars: int = 2,
    track_idx: int = 8,
    clip_slot: int = 0,
) -> dict[str, Any]:
    """Validate an edited Drum Rack step-grid note list and emit AbletonOSC clip messages."""
    try:
        bpm_val = float(bpm)
        bars_val = int(bars)
        track_val = int(track_idx)
        slot_val = int(clip_slot)
    except (TypeError, ValueError) as exc:
        return {
            "ok": False,
            "bpm": 120.0,
            "bars": 2,
            "beats_total": 8.0,
            "onset_count": 0,
            "notes": [],
            "osc_messages": [],
            "error": f"Invalid numeric clip parameter: {exc}",
        }

    if bpm_val <= 0 or bars_val < 1:
        return {
            "ok": False,
            "bpm": bpm_val,
            "bars": bars_val,
            "beats_total": float(max(0, bars_val) * 4),
            "onset_count": 0,
            "notes": [],
            "osc_messages": [],
            "error": "bpm must be positive and bars must be >= 1",
        }

    beats_total = float(bars_val * 4)
    cleaned: list[dict[str, Any]] = []
    seen: set[tuple[int, float]] = set()
    for raw in notes:
        if not isinstance(raw, dict):
            continue
        try:
            pitch = max(0, min(127, int(raw.get("pitch", DRUM_PITCH_KICK))))
            start_beat = round(float(raw.get("start_beat", 0.0)), 4)
            duration = max(0.05, min(beats_total, round(float(raw.get("duration", 0.225)), 4)))
            velocity = max(1, min(127, int(raw.get("velocity", 104))))
            mute = 1 if int(raw.get("mute", 0)) else 0
        except (TypeError, ValueError):
            continue
        if start_beat < 0.0 or start_beat >= beats_total:
            continue
        key = (pitch, start_beat)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(
            {
                "pitch": pitch,
                "drum": _PITCH_TO_NAME.get(pitch, "hit"),
                "start_beat": start_beat,
                "duration": duration,
                "velocity": velocity,
                "mute": mute,
            }
        )

    cleaned.sort(key=lambda n: (n["start_beat"], n["pitch"]))
    osc_messages = build_ableton_drum_clip_messages(
        cleaned,
        bars=bars_val,
        track_idx=track_val,
        clip_slot=slot_val,
    )
    return {
        "ok": True,
        "bpm": bpm_val,
        "bars": bars_val,
        "beats_total": beats_total,
        "onset_count": len(cleaned),
        "notes": cleaned,
        "osc_messages": osc_messages,
        "error": None,
    }
