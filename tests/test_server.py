"""End-to-end loopback HTTP tests for `bridge.server`."""

from __future__ import annotations

import base64
import io
import json
import re
import struct
import sys
import threading
import urllib.request
import wave
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bridge.drum_capture import (  # noqa: E402
    DRUM_PITCH_HAT,
    DRUM_PITCH_KICK,
    DRUM_PITCH_SNARE,
    synthesize_test_beat_wav,
)
from bridge.server import build_server  # noqa: E402


@pytest.fixture()
def bridge_url():
    """Start `StudioHTTPServer` in dry-run mode on an ephemeral loopback port."""
    server = build_server(host="127.0.0.1", port=0, dry_run=True)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def _get_raw(url: str) -> tuple[int, str, bytes]:
    with urllib.request.urlopen(url, timeout=5.0) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read()


def _post_json(url: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _make_silent_wav(frames: int = 1600, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{frames}h", *([0] * frames)))
    return buf.getvalue()


def test_static_assets_served(bridge_url: str) -> None:
    status_root, ctype_root, body_root = _get_raw(f"{bridge_url}/")
    assert status_root == 200
    assert "text/html" in ctype_root
    assert b"Studio Rig AI" in body_root

    status_js, ctype_js, body_js = _get_raw(f"{bridge_url}/app.js")
    assert status_js == 200
    assert "javascript" in ctype_js
    assert b"/api/status" in body_js


def test_api_status_shape_and_no_secrets(bridge_url: str) -> None:
    status, ctype, raw = _get_raw(f"{bridge_url}/api/status")
    assert status == 200
    assert "application/json" in ctype
    data = json.loads(raw.decode("utf-8"))

    assert data["ok"] is True
    assert data["dry_run"] is True
    for key in ("osc", "stt", "audio_inputs", "openclaw"):
        assert key in data

    assert "target_model" in data["openclaw"]
    serialized = json.dumps(data).lower()
    for secret_word in ("authorization", "bearer", "api_key", "apikey", "password"):
        assert secret_word not in serialized
    assert "token" not in data["openclaw"]


def test_api_command_wake_word_gating(bridge_url: str) -> None:
    status_rej, rejected = _post_json(
        f"{bridge_url}/api/command",
        {"utterance": "arm guitar", "require_wake_word": True},
    )
    assert status_rej == 200
    assert rejected["ok"] is True
    assert rejected["matched"] is False
    assert rejected["wake_word_detected"] is False
    assert rejected["osc_actions"] == []
    assert rejected["midi_actions"] == []

    status_ok, accepted = _post_json(
        f"{bridge_url}/api/command",
        {
            "utterance": "studio, start up a project in 130 bpm and prime the instruments to record",
            "require_wake_word": True,
        },
    )
    assert status_ok == 200
    assert accepted["ok"] is True
    assert accepted["matched"] is True
    assert accepted["wake_word_detected"] is True
    assert "set_tempo" in accepted["intents"]
    assert "prime_instruments" in accepted["intents"]
    osc_pairs = [(a["address"], a["args"]) for a in accepted["osc_actions"]]
    assert ("/live/song/set/tempo", [130.0]) in osc_pairs
    assert all(r["dry_run"] is True and r["sent"] is False for r in accepted["osc_results"])


def test_api_ptt_rms_gate_and_fallback_execution(bridge_url: str) -> None:
    silent_b64 = base64.b64encode(_make_silent_wav()).decode("ascii")
    status_gated, gated = _post_json(
        f"{bridge_url}/api/ptt",
        {
            "wav_b64": silent_b64,
            "mime_type": "audio/wav",
            "min_rms_dbfs": -32.0,
            "require_wake_word": True,
        },
    )
    assert status_gated == 200
    assert gated["ok"] is True
    assert gated["gated"] is True
    assert gated["levels"]["rms_dbfs"] < -32.0

    loud_b64 = base64.b64encode(synthesize_test_beat_wav(bpm=120.0, bars=1)).decode("ascii")
    with mock.patch(
        "bridge.server.transcribe_audio_bytes",
        return_value={"ok": False, "text": "", "backend": "none", "latency_ms": 0, "error": "no local whisper"},
    ):
        status_exec, executed = _post_json(
            f"{bridge_url}/api/ptt",
            {
                "wav_b64": loud_b64,
                "mime_type": "audio/wav",
                "min_rms_dbfs": -32.0,
                "require_wake_word": True,
                "fallback_transcript": "studio, punch in loop track 1",
            },
        )
    assert status_exec == 200
    assert executed["ok"] is True
    assert executed["gated"] is False
    assert executed["stt"]["backend"] == "web-speech-fallback"
    assert executed["execution"]["matched"] is True
    midi = executed["execution"]["midi_actions"]
    assert any(
        m["device"] == "BOSS RC-500"
        and m["channel"] == 14
        and m["type"] == "cc"
        and m["number"] == 80
        for m in midi
    )


def test_api_drum_capture_demo_quantized_notes(bridge_url: str) -> None:
    status, data = _post_json(
        f"{bridge_url}/api/drum-capture",
        {"demo": True, "bpm": 130, "bars": 2, "execute_osc": True},
    )
    assert status == 200
    assert data["ok"] is True
    assert data["demo"] is True
    pitches = {note["pitch"] for note in data["notes"]}
    assert {DRUM_PITCH_KICK, DRUM_PITCH_SNARE, DRUM_PITCH_HAT}.issubset(pitches)
    assert len(data["notes"]) >= 16

    addrs = [msg["address"] for msg in data["osc_messages"]]
    assert "/live/clip_slot/create_clip" in addrs
    assert "/live/clip/add/notes" in addrs
    assert "/live/clip_slot/fire" in addrs
    assert len(data["osc_results"]) == len(data["osc_messages"])
    assert all(r["dry_run"] is True and r["sent"] is False for r in data["osc_results"])


def test_api_ask_offline_troubleshoot(bridge_url: str) -> None:
    status, data = _post_json(
        f"{bridge_url}/api/ask",
        {
            "query": "How do AUX 1 and SUB interact so global pedals and the RC-500 never form a feedback loop?",
            "mode": "troubleshoot",
            "allow_llm": False,
        },
    )
    assert status == 200
    assert data["ok"] is True
    assert data["mode"] == "troubleshoot"
    assert data["provider"] == "local-manual-index"
    assert data["safety_warnings"]
    assert data["citations"]

    answer = data["answer"]
    assert isinstance(answer, str) and len(answer) > 40
    assert not re.match(r"^(sure|hello|hi|hey|happy to help|of course)\b", answer, re.I)
    assert not re.search(r"\b(i am|i'm|i can|i will|my name)\b", answer, re.I)
