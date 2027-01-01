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


def test_api_ableton_state_setup_track_transport_and_custom_drum_grid(bridge_url: str) -> None:
    status_st, ctype_st, raw_st = _get_raw(f"{bridge_url}/api/ableton/state")
    assert status_st == 200
    assert "application/json" in ctype_st
    st = json.loads(raw_st.decode("utf-8"))
    assert st["ok"] is True
    assert len(st["tracks"]) == 9
    assert st["tracks"][0]["monitoring_state"] == 2
    assert st["tracks"][8]["kind"] == "midi"

    status_rig, rig = _post_json(
        f"{bridge_url}/api/ableton/setup-rig",
        {"mode": "setup", "preset": "print_loops_fx"},
    )
    assert status_rig == 200
    assert rig["ok"] is True
    assert rig["state"]["tracks"][7]["arm"] is True
    assert rig["state"]["tracks"][0]["arm"] is False

    status_trk, trk = _post_json(
        f"{bridge_url}/api/ableton/track",
        {"action": "set", "track_index": 1, "name": "2 Guitar Amp", "mute": True, "monitoring_state": 1},
    )
    assert status_trk == 200
    assert trk["state"]["tracks"][1]["name"] == "2 Guitar Amp"
    assert trk["state"]["tracks"][1]["mute"] is True
    assert trk["state"]["tracks"][1]["monitoring_state"] == 1

    status_add, added = _post_json(
        f"{bridge_url}/api/ableton/track",
        {"action": "create_audio", "name": "Perc Overdub", "arm": True},
    )
    assert status_add == 200
    assert len(added["state"]["tracks"]) == 10
    assert added["state"]["tracks"][9]["name"] == "Perc Overdub"

    status_tr, tr = _post_json(
        f"{bridge_url}/api/ableton/transport",
        {"action": "set_tempo", "bpm": 118.5},
    )
    assert status_tr == 200
    assert tr["state"]["song"]["tempo"] == 118.5

    status_sc, sc = _post_json(
        f"{bridge_url}/api/ableton/transport",
        {"action": "fire_scene", "scene_index": 1},
    )
    assert status_sc == 200
    assert sc["state"]["song"]["is_playing"] is True
    assert sc["state"]["tracks"][7]["clips"][1]["is_recording"] is True

    # Custom clickable drum step grid -> OSC clip
    status_dm, dm = _post_json(
        f"{bridge_url}/api/drum-capture",
        {
            "bpm": 118.5,
            "bars": 1,
            "target_track": 8,
            "clip_slot": 0,
            "execute_osc": True,
            "notes": [
                {"pitch": 36, "start_beat": 0.0, "duration": 0.225, "velocity": 115},
                {"pitch": 38, "start_beat": 1.0, "duration": 0.225, "velocity": 108},
                {"pitch": 42, "start_beat": 0.5, "duration": 0.225, "velocity": 90},
            ],
        },
    )
    assert status_dm == 200
    assert dm["ok"] is True
    assert dm["onset_count"] == 3
    addrs = [m["address"] for m in dm["osc_messages"]]
    assert addrs == [
        "/live/clip_slot/create_clip",
        "/live/clip/add/notes",
        "/live/clip_slot/fire",
    ]


def test_api_duplicate_track_and_voice_duplicate(bridge_url: str) -> None:
    status, dup = _post_json(
        f"{bridge_url}/api/ableton/track",
        {"action": "duplicate", "track_index": 0},
    )
    assert status == 200
    assert dup["ok"] is True
    assert dup["created_name"] == "1 Roland Piano · 2"
    assert dup["created_index"] == 1
    assert dup["state"]["tracks"][1]["ext_in"] == "1"
    assert dup["state"]["tracks"][1]["monitoring_state"] == 2

    status_ren, ren = _post_json(
        f"{bridge_url}/api/ableton/track",
        {"action": "set", "track_index": 1, "name": "Strings", "keep_prefix": True},
    )
    assert status_ren == 200
    assert ren["state"]["tracks"][1]["name"] == "1 Roland Piano · Strings"

    status_cmd, cmd = _post_json(
        f"{bridge_url}/api/command",
        {"utterance": "duplicate roland piano", "execute_osc": True},
    )
    assert status_cmd == 200
    assert cmd["matched"] is True
    assert cmd["pipeline_actions"][0]["created_name"] == "1 Roland Piano · 3"

    # Voice command "mute bass" should target the shifted Bass index (6, not 4!).
    status_bass, bass = _post_json(
        f"{bridge_url}/api/command",
        {"utterance": "mute bass", "execute_osc": True},
    )
    assert status_bass == 200
    assert ("/live/track/set/mute", [6, 1]) in [(a["address"], a["args"]) for a in bass["osc_actions"]]


def test_api_system_update_dirty_and_clean_ff(bridge_url: str) -> None:
    from bridge import updater

    # Dirty tracked tree must skip pull without clobbering local changes.
    dirty_proc = mock.Mock(returncode=0, stdout=" M web/app.js\n", stderr="")
    sha_proc = mock.Mock(returncode=0, stdout="abc1234\n", stderr="")
    with mock.patch("bridge.updater._run_git", side_effect=[sha_proc, sha_proc, dirty_proc]):
        dirty_res = updater.pull_latest_updates(REPO_ROOT)
    assert dirty_res["ok"] is True
    assert dirty_res["updated"] is False
    assert dirty_res["dirty"] is True

    # Clean fast-forward update via HTTP endpoint detects bridge/*.py change safely.
    with mock.patch(
        "bridge.server.pull_latest_updates",
        return_value={
            "ok": True,
            "updated": True,
            "dirty": False,
            "old_sha": "1111111",
            "current_sha": "2222222",
            "py_changed": True,
            "message": "Updated 1111111 -> 2222222",
        },
    ):
        status_upd, upd = _post_json(
            f"{bridge_url}/api/system/update",
            {"allow_restart": False},
        )
    assert status_upd == 200
    assert upd["ok"] is True
    assert upd["updated"] is True
    assert upd["restarting"] is False
    assert upd["current_sha"] == "2222222"


def test_api_ableton_diagnostics_test_launch_and_new_session(bridge_url: str) -> None:
    status_d, _, raw_d = _get_raw(f"{bridge_url}/api/ableton/diagnostics")
    assert status_d == 200
    diag = json.loads(raw_d.decode("utf-8"))
    assert diag["ok"] is True
    assert "status" in diag
    assert "steps" in diag
    assert str(Path.home()) not in json.dumps(diag)

    status_t, test_res = _post_json(f"{bridge_url}/api/ableton/test", {})
    assert status_t == 200
    assert "test" in test_res
    assert "diagnostics" in test_res

    with mock.patch(
        "bridge.server.launch_ableton_live",
        return_value={
            "ok": True,
            "launched": True,
            "was_running": False,
            "app": "Ableton Live 12 Suite.app",
            "osc_reachable": False,
            "ableton_version": None,
            "diagnostics": diag,
        },
    ):
        status_l, launch_res = _post_json(f"{bridge_url}/api/ableton/launch", {"wait_for_osc": False})
    assert status_l == 200
    assert launch_res["ok"] is True
    assert launch_res["launch"]["launched"] is True

    # Offline shadow new-session reset.
    status_ns, ns_res = _post_json(
        f"{bridge_url}/api/ableton/new-session",
        {"preset": "synths_keys", "tempo": 128.0, "allow_shadow": True},
    )
    assert status_ns == 200
    assert ns_res["ok"] is True
    assert len(ns_res["state"]["tracks"]) == 9
    assert ns_res["state"]["song"]["tempo"] == 128.0
    assert ns_res["state"]["tracks"][0]["arm"] is True
    assert ns_res["state"]["tracks"][4]["arm"] is False

    # Scene create/rename and track delete via HTTP API.
    status_sc, sc_res = _post_json(f"{bridge_url}/api/ableton/transport", {"action": "create_scene", "name": "Bridge"})
    assert status_sc == 200
    assert sc_res["state"]["scenes"][-1]["name"] == "Bridge"

    status_del, del_res = _post_json(f"{bridge_url}/api/ableton/track", {"action": "delete", "track_index": 8})
    assert status_del == 200
    assert len(del_res["state"]["tracks"]) == 8

