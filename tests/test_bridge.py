"""Tests for studio-rig-ai local bridge (OSC, intents, drum capture, Whisper STT)."""

from __future__ import annotations

import io
import math
import socket
import struct
import sys
import threading
import wave
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bridge.drum_capture import (
    DRUM_PITCH_HAT,
    DRUM_PITCH_KICK,
    DRUM_PITCH_SNARE,
    synthesize_test_beat_wav,
    wav_to_drum_notes,
)
from bridge.intents import execute_command, parse_studio_command
from bridge.osc_client import AbletonOSCClient, decode_osc_packet, encode_osc_message
from bridge.ptt_whisper import (
    compute_wav_levels,
    detect_stt_backends,
    list_audio_input_devices,
    transcribe_audio_bytes,
)


# ---------------------------------------------------------------------------
# OSC 1.0 codec & UDP client tests
# ---------------------------------------------------------------------------


def test_osc_encode_decode_roundtrip_and_padding() -> None:
    # Address lengths and string lengths hitting 0, 1, 2, 3 byte padding boundaries.
    cases = [
        ("/a", []),
        ("/ab", [""]),
        ("/abc", ["abc"]),
        ("/abcd", ["abcd", 42, -7, 130.5, True, False]),
        ("/live/clip/add/notes", [8, 0, 36, 0.0, 0.225, 118, 0]),
    ]
    for address, args in cases:
        packet = encode_osc_message(address, args)
        assert len(packet) % 4 == 0
        decoded_addr, decoded_args = decode_osc_packet(packet)
        assert decoded_addr == address
        assert len(decoded_args) == len(args)
        for orig, got in zip(args, decoded_args):
            if isinstance(orig, bool):
                assert got == (1 if orig else 0)
                assert type(got) is int
            elif isinstance(orig, float):
                assert math.isclose(got, orig, rel_tol=1e-6, abs_tol=1e-6)
            else:
                assert got == orig


def test_osc_rejects_invalid_packets() -> None:
    with pytest.raises(ValueError):
        encode_osc_message("no_slash", [])
    with pytest.raises(ValueError):
        encode_osc_message("/bad\x00addr", [])
    with pytest.raises(TypeError):
        encode_osc_message("/bad", [object()])
    with pytest.raises(ValueError):
        decode_osc_packet(b"")
    with pytest.raises(ValueError):
        decode_osc_packet(b"#bundle\x00" + b"\x00" * 16)
    with pytest.raises(ValueError):
        decode_osc_packet(b"/truncated\x00\x00,i\x00\x00\x00")


def test_osc_client_udp_loopback_and_timeout() -> None:
    received: list[tuple[str, list]] = []
    ready = threading.Event()
    stop = threading.Event()

    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    server_port = server.getsockname()[1]
    server.settimeout(0.1)

    def _serve() -> None:
        ready.set()
        while not stop.is_set():
            try:
                data, addr = server.recvfrom(65535)
            except TimeoutError:
                continue
            except OSError:
                break
            osc_addr, osc_args = decode_osc_packet(data)
            received.append((osc_addr, osc_args))
            if osc_addr == "/live/application/get/version":
                reply = encode_osc_message(osc_addr, [12, 1])
                server.sendto(reply, addr)
            elif osc_addr == "/live/song/get/tempo":
                reply = encode_osc_message(osc_addr, [130.0])
                server.sendto(reply, addr)

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    ready.wait(timeout=1.0)
    try:
        client = AbletonOSCClient(host="127.0.0.1", port=server_port, reply_port=0)

        send_res = client.send("/live/song/set/tempo", [130.0])
        assert send_res["sent"] is True
        assert send_res["dry_run"] is False
        assert send_res["error"] is None

        query_res = client.query("/live/song/get/tempo", timeout=0.5)
        assert query_res["ok"] is True
        assert math.isclose(query_res["reply"][0], 130.0, rel_tol=1e-5)

        ping_res = client.ping(timeout=0.5)
        assert ping_res["reachable"] is True
        assert ping_res["version"] == "12.1"

        assert ("/live/song/set/tempo", [130.0]) in received
    finally:
        stop.set()
        server.close()
        thread.join(timeout=1.0)

    # Confirm clean timeout against an unbound local port.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tmp:
        tmp.bind(("127.0.0.1", 0))
        unused_port = tmp.getsockname()[1]
    dead_client = AbletonOSCClient(host="127.0.0.1", port=unused_port, reply_port=0)
    timed_out = dead_client.query("/live/song/get/tempo", timeout=0.08)
    assert timed_out["ok"] is False
    assert timed_out["error"] == "timeout"
    assert dead_client.ping(timeout=0.08)["reachable"] is False

    # Confirm dry_run skips network transmission.
    dry_client = AbletonOSCClient(dry_run=True)
    dry_send = dry_client.send("/live/song/start_playing")
    assert dry_send["sent"] is False
    assert dry_send["dry_run"] is True
    assert dry_send["bytes"] > 0
    assert dry_client.ping()["reachable"] is False


# ---------------------------------------------------------------------------
# Intent parser & executor tests
# ---------------------------------------------------------------------------


def test_intent_project_startup_and_prime() -> None:
    res = parse_studio_command("Hi lets start up a project in 130 bpm and prime the instruments to record")
    assert res["matched"] is True
    assert "set_tempo" in res["intents"]
    assert "prime_instruments" in res["intents"]

    osc = [(a["address"], a["args"]) for a in res["osc_actions"]]
    assert ("/live/song/set/tempo", [130.0]) in osc
    assert ("/live/song/set/metronome", [1]) in osc
    for idx in (0, 1, 2, 3, 4, 5, 6):
        assert ("/live/track/set/arm", [idx, 1]) in osc
    assert ("/live/track/set/arm", [7, 1]) not in osc

    midi = res["midi_actions"]
    assert any(m["device"] == "BOSS RC-500" and m["channel"] == 14 and m["type"] == "pc" and m["number"] == 0 for m in midi)


def test_intent_beatbox_drum_pipeline() -> None:
    res = parse_studio_command("lay down a drum beat")
    assert res["matched"] is True
    assert "capture_drum_beat" in res["intents"]
    assert ("/live/track/set/arm", [5, 1]) in [(a["address"], a["args"]) for a in res["osc_actions"]]
    assert ("/live/song/set/metronome", [1]) in [(a["address"], a["args"]) for a in res["osc_actions"]]
    assert res["pipeline_actions"][0]["action"] == "capture_drum_beat"
    assert res["pipeline_actions"][0]["params"] == {
        "bars": 2,
        "source_track": 5,
        "source_channel": 6,
        "target_track": 8,
        "clip_slot": 0,
    }

    res4 = parse_studio_command("record a 4 bar beatbox")
    assert res4["pipeline_actions"][0]["params"]["bars"] == 4
    assert res4["pipeline_actions"][0]["params"]["source_track"] == 5
    assert "start_recording" not in res4["intents"]

    mic2 = parse_studio_command("lay down a drum beat on mic 2")
    assert mic2["pipeline_actions"][0]["params"]["source_track"] == 6
    assert mic2["pipeline_actions"][0]["params"]["source_channel"] == 7
    assert ("/live/track/set/arm", [6, 1]) in [(a["address"], a["args"]) for a in mic2["osc_actions"]]

    doumbek = parse_studio_command("convert doumbek to drums")
    assert doumbek["pipeline_actions"][0]["params"]["source_track"] == 6
    assert ("/live/track/set/arm", [6, 1]) in [(a["address"], a["args"]) for a in doumbek["osc_actions"]]


def test_intent_wake_word_gating() -> None:
    # Without require_wake_word, leading wake word is stripped and both parse identically.
    plain = parse_studio_command("start up a project in 130 BPM", require_wake_word=False)
    woke = parse_studio_command("Studio, start up a project in 130 BPM", require_wake_word=False)
    assert plain["wake_word_detected"] is False
    assert woke["wake_word_detected"] is True
    assert woke["cleaned_utterance"] == "start up a project in 130 BPM"
    assert woke["intents"] == plain["intents"]
    assert woke["osc_actions"] == plain["osc_actions"]

    # With require_wake_word=True, chatter without wake word is ignored safely.
    ignored = parse_studio_command("start up a project in 130 BPM", require_wake_word=True)
    assert ignored["matched"] is False
    assert ignored["wake_word_detected"] is False
    assert ignored["osc_actions"] == []
    assert ignored["midi_actions"] == []
    assert ignored["summary"] == "Ignored (no wake word in hands-free mode)"

    accepted = parse_studio_command("Hey studio, undo last loop", require_wake_word=True)
    assert accepted["matched"] is True
    assert accepted["wake_word_detected"] is True
    assert accepted["cleaned_utterance"] == "undo last loop"
    assert accepted["midi_actions"][0]["number"] == 84


def test_intent_rc500_minilogue_fa08_and_transport() -> None:
    punch = parse_studio_command("punch in loop track 1")
    assert punch["osc_actions"] == []  # must not confuse RC-500 Track 1 with Ableton Track 0
    assert punch["midi_actions"][0]["channel"] == 14
    assert punch["midi_actions"][0]["type"] == "cc"
    assert punch["midi_actions"][0]["number"] == 80

    stop_t2 = parse_studio_command("stop loop track 2")
    assert stop_t2["midi_actions"][0]["number"] == 83
    assert stop_t2["osc_actions"] == []

    undo = parse_studio_command("undo last loop")
    assert undo["midi_actions"][0]["channel"] == 14
    assert undo["midi_actions"][0]["number"] == 84

    all_start = parse_studio_command("start all loops")
    assert all_start["midi_actions"][0]["number"] == 85

    fx = parse_studio_command("toggle loop fx")
    assert fx["midi_actions"][0]["number"] == 86

    rhythm = parse_studio_command("toggle rc-500 rhythm")
    assert rhythm["midi_actions"][0]["number"] == 87

    mem = parse_studio_command("switch rc-500 to memory 5")
    assert mem["midi_actions"][0]["type"] == "pc"
    assert mem["midi_actions"][0]["number"] == 4

    cutoff = parse_studio_command("set minilogue cutoff to 80%")
    assert cutoff["midi_actions"][0]["channel"] == 3
    assert cutoff["midi_actions"][0]["type"] == "cc"
    assert cutoff["midi_actions"][0]["number"] == 43
    assert cutoff["midi_actions"][0]["value"] == 102

    ml_patch = parse_studio_command("load minilogue patch 12")
    assert ml_patch["midi_actions"][0]["channel"] == 3
    assert ml_patch["midi_actions"][0]["type"] == "pc"
    assert ml_patch["midi_actions"][0]["number"] == 11

    fa_prog = parse_studio_command("load fa-08 program 7")
    assert fa_prog["midi_actions"][0]["channel"] == 1
    assert fa_prog["midi_actions"][0]["type"] == "pc"
    assert fa_prog["midi_actions"][0]["number"] == 6

    disarm = parse_studio_command("disarm all")
    disarm_osc = [(a["address"], a["args"]) for a in disarm["osc_actions"]]
    assert ("/live/track/set/arm", [0, 0]) in disarm_osc
    assert ("/live/track/set/arm", [8, 0]) in disarm_osc

    sel = parse_studio_command("arm guitar and mute bass and solo casio")
    sel_osc = [(a["address"], a["args"]) for a in sel["osc_actions"]]
    assert ("/live/track/set/arm", [3, 1]) in sel_osc
    assert ("/live/track/set/mute", [4, 1]) in sel_osc
    assert ("/live/track/set/solo", [1, 1]) in sel_osc

    click_off = parse_studio_command("turn off click")
    assert ("/live/song/set/metronome", [0]) in [(a["address"], a["args"]) for a in click_off["osc_actions"]]

    roll = parse_studio_command("roll tape")
    roll_osc = [(a["address"], a["args"]) for a in roll["osc_actions"]]
    assert ("/live/song/set/record_mode", [1]) in roll_osc
    assert ("/live/song/start_playing", []) in roll_osc

    cap = parse_studio_command("capture midi")
    assert ("/live/song/capture_midi", []) in [(a["address"], a["args"]) for a in cap["osc_actions"]]


def test_intent_safety_blocks_delete_and_phantom() -> None:
    res = parse_studio_command("delete track 1 and turn on +48V phantom power")
    assert res["matched"] is False
    assert res["osc_actions"] == []
    assert res["midi_actions"] == []
    assert any("phantom" in note.lower() or "48v" in note.lower() for note in res["safety_notes"])
    assert any("delete" in note.lower() or "destructive" in note.lower() for note in res["safety_notes"])


def test_intent_new_ableton_session_commands() -> None:
    setup = parse_studio_command("initialize studio tracks")
    assert "setup_studio_tracks" in setup["intents"]
    assert setup["pipeline_actions"][0]["action"] == "setup_studio_tracks"

    scene = parse_studio_command("fire scene 2")
    assert "fire_scene" in scene["intents"]
    assert ("/live/scene/fire", [1]) in [(a["address"], a["args"]) for a in scene["osc_actions"]]

    stop_clips = parse_studio_command("stop all clips")
    assert "stop_all_clips" in stop_clips["intents"]
    assert "stop_playback" not in stop_clips["intents"]
    assert ("/live/song/stop_all_clips", []) in [(a["address"], a["args"]) for a in stop_clips["osc_actions"]]

    srec = parse_studio_command("session record")
    assert "session_record" in srec["intents"]
    assert "start_recording" not in srec["intents"]
    assert ("/live/song/trigger_session_record", []) in [(a["address"], a["args"]) for a in srec["osc_actions"]]

    undo_live = parse_studio_command("undo")
    assert "ableton_undo" in undo_live["intents"]
    assert ("/live/song/undo", []) in [(a["address"], a["args"]) for a in undo_live["osc_actions"]]

    tap = parse_studio_command("tap tempo")
    assert "tap_tempo" in tap["intents"]
    assert ("/live/song/tap_tempo", []) in [(a["address"], a["args"]) for a in tap["osc_actions"]]

    loop_on = parse_studio_command("arrangement loop on")
    assert "loop_on" in loop_on["intents"]
    assert ("/live/song/set/loop", [1]) in [(a["address"], a["args"]) for a in loop_on["osc_actions"]]

    mon_off = parse_studio_command("monitor off on vocals")
    assert "set_monitoring" in mon_off["intents"]
    assert ("/live/track/set/current_monitoring_state", [5, 2]) in [
        (a["address"], a["args"]) for a in mon_off["osc_actions"]
    ]

    roland_fx = parse_studio_command("arm roland piano and arm fx send")
    rfx_osc = [(a["address"], a["args"]) for a in roland_fx["osc_actions"]]
    assert ("/live/track/set/arm", [0, 1]) in rfx_osc
    assert ("/live/track/set/arm", [7, 1]) in rfx_osc

    dup_cmd = parse_studio_command("duplicate roland piano")
    assert "duplicate_track" in dup_cmd["intents"]
    assert dup_cmd["pipeline_actions"][0]["action"] == "duplicate_track"
    assert dup_cmd["pipeline_actions"][0]["params"]["blueprint_index"] == 0

    # Shifted track_resolver test: after duplicating Roland Piano, Bass sits at index 5 instead of 4.
    shifted = parse_studio_command(
        "arm bass",
        track_resolver=lambda bp_idx, layer=None: [bp_idx + 1] if bp_idx >= 1 else [0, 1],
    )
    assert ("/live/track/set/arm", [5, 1]) in [(a["address"], a["args"]) for a in shifted["osc_actions"]]

    open_ab = parse_studio_command("open ableton and start a new ableton session")
    assert "open_ableton_session" in open_ab["intents"]
    assert open_ab["pipeline_actions"][0]["action"] == "open_ableton_session"
    assert open_ab["pipeline_actions"][0]["params"]["build_rig"] is True

    launch_only = parse_studio_command("launch ableton")
    assert "open_ableton_session" in launch_only["intents"]
    assert launch_only["pipeline_actions"][0]["params"]["build_rig"] is False


def test_execute_command_dry_run() -> None:
    client = AbletonOSCClient(dry_run=True)
    res = execute_command("set tempo to 96.5 and turn on click", client, execute_osc=True)
    assert len(res["osc_results"]) == 2
    assert all(r["dry_run"] is True and r["sent"] is False for r in res["osc_results"])

    skipped = execute_command("play", client, execute_osc=False)
    assert skipped["osc_results"] == []


# ---------------------------------------------------------------------------
# Drum capture tests
# ---------------------------------------------------------------------------


def test_drum_capture_synthetic_beat_and_osc_encoding() -> None:
    wav_bytes = synthesize_test_beat_wav(bpm=120.0, bars=1, sample_rate=16000)
    res = wav_to_drum_notes(wav_bytes, bpm=120.0, bars=1, grid=16)

    assert res["ok"] is True
    assert res["error"] is None
    assert res["onset_count"] >= 8

    hits = {(n["pitch"], n["start_beat"]) for n in res["notes"]}
    assert (DRUM_PITCH_KICK, 0.0) in hits
    assert (DRUM_PITCH_KICK, 2.0) in hits
    assert (DRUM_PITCH_SNARE, 1.0) in hits
    assert (DRUM_PITCH_SNARE, 3.0) in hits
    assert (DRUM_PITCH_HAT, 0.5) in hits
    assert (DRUM_PITCH_HAT, 1.5) in hits
    assert (DRUM_PITCH_HAT, 2.5) in hits
    assert (DRUM_PITCH_HAT, 3.5) in hits

    for note in res["notes"]:
        assert 45 <= note["velocity"] <= 124

    msgs = res["osc_messages"]
    assert msgs[0]["address"] == "/live/clip_slot/create_clip"
    assert msgs[0]["args"] == [8, 0, 4.0]
    assert msgs[1]["address"] == "/live/clip/add/notes"
    assert msgs[1]["args"][:2] == [8, 0]
    assert (len(msgs[1]["args"]) - 2) % 5 == 0
    assert msgs[2]["address"] == "/live/clip_slot/fire"
    assert msgs[2]["args"] == [8, 0]

    # Verify every generated OSC command encodes cleanly under OSC 1.0.
    for msg in msgs:
        pkt = encode_osc_message(msg["address"], msg["args"])
        addr, args = decode_osc_packet(pkt)
        assert addr == msg["address"]
        assert len(args) == len(msg["args"])


def test_drum_capture_stereo_and_error_handling() -> None:
    mono_wav = synthesize_test_beat_wav(bpm=130.0, bars=2, sample_rate=16000)
    with wave.open(io.BytesIO(mono_wav), "rb") as wf:
        mono_samples = struct.unpack(f"<{wf.getnframes()}h", wf.readframes(wf.getnframes()))
    stereo_buf = io.BytesIO()
    with wave.open(stereo_buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        interleaved = []
        for s in mono_samples:
            interleaved.extend((s, s))
        wf.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))

    res = wav_to_drum_notes(stereo_buf.getvalue(), bpm=130.0, bars=2, grid=16)
    assert res["ok"] is True
    assert res["onset_count"] >= 16

    empty_res = wav_to_drum_notes(b"", bpm=120.0, bars=1)
    assert empty_res["ok"] is False

    bad_res = wav_to_drum_notes(b"not a wav file", bpm=120.0, bars=1)
    assert bad_res["ok"] is False


# ---------------------------------------------------------------------------
# Push-to-Talk Whisper STT tests
# ---------------------------------------------------------------------------


def test_ptt_whisper_detection_and_graceful_fallback() -> None:
    info = detect_stt_backends()
    for key in (
        "mlx_whisper",
        "whisper_cpp",
        "faster_whisper",
        "openai_whisper",
        "ffmpeg",
        "afconvert",
        "preferred_backend",
    ):
        assert key in info

    empty_res = transcribe_audio_bytes(b"")
    assert empty_res["ok"] is False
    assert empty_res["backend"] == "none"

    wav_bytes = synthesize_test_beat_wav(bpm=120.0, bars=1, sample_rate=16000)
    no_backend = {
        "mlx_whisper": False,
        "whisper_cpp": False,
        "whisper_cpp_bin": None,
        "whisper_cpp_model": None,
        "whisper_cpp_model_exists": False,
        "faster_whisper": False,
        "openai_whisper": False,
        "ffmpeg": info["ffmpeg"],
        "ffmpeg_bin": info["ffmpeg_bin"],
        "afconvert": info["afconvert"],
        "afconvert_bin": info["afconvert_bin"],
        "audio_converter": info["audio_converter"],
        "preferred_backend": None,
        "install_hint": "pip install mlx-whisper",
    }
    with mock.patch("bridge.ptt_whisper.detect_stt_backends", return_value=no_backend):
        res = transcribe_audio_bytes(wav_bytes, mime_type="audio/wav")
    assert res["ok"] is False
    assert res["backend"] == "none"
    assert "mlx-whisper" in (res["error"] or "")

    # Verify dispatch path when mlx_whisper is available.
    fake_backend = dict(no_backend, mlx_whisper=True, preferred_backend="mlx_whisper")
    with (
        mock.patch("bridge.ptt_whisper.detect_stt_backends", return_value=fake_backend),
        mock.patch("bridge.ptt_whisper._run_mlx_whisper", return_value="start at 130 bpm") as runner,
    ):
        ok_res = transcribe_audio_bytes(wav_bytes, mime_type="audio/wav")
    assert ok_res["ok"] is True
    assert ok_res["text"] == "start at 130 bpm"
    assert ok_res["backend"] == "mlx_whisper"
    assert ok_res["error"] is None
    # Temp directory must be cleaned up after transcription.
    called_wav = runner.call_args.args[0]
    assert not called_wav.exists()


def test_compute_wav_levels_and_audio_device_flags() -> None:
    # Pure silence -> -96.0 dBFS floor.
    silent_buf = io.BytesIO()
    with wave.open(silent_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<1600h", *([0] * 1600)))
    silent_levels = compute_wav_levels(silent_buf.getvalue())
    assert silent_levels["rms_dbfs"] == -96.0
    assert silent_levels["peak_dbfs"] == -96.0

    # Loud synthesized beat -> well above room-bleed floor.
    beat_wav = synthesize_test_beat_wav(bpm=120.0, bars=1, sample_rate=16000)
    beat_levels = compute_wav_levels(beat_wav)
    assert -40.0 < beat_levels["rms_dbfs"] < 0.0
    assert -6.0 < beat_levels["peak_dbfs"] <= 0.0

    # Empty / corrupt bytes fail safely at floor.
    assert compute_wav_levels(b"") == {"rms_dbfs": -96.0, "peak_dbfs": -96.0}

    # Verify Model 12 mixer flagging and preference for dedicated USB mic.
    fake_json = (
        '{"SPAudioDataType":[{"_items":['
        '{"_name":"TASCAM Model 12","coreaudio_device_input":12},'
        '{"_name":"Scarlett Solo USB","coreaudio_device_input":2}'
        ']}]}'
    )
    fake_proc = mock.Mock(returncode=0, stdout=fake_json, stderr="")
    with (
        mock.patch("bridge.ptt_whisper.shutil.which", return_value="/usr/sbin/system_profiler"),
        mock.patch("bridge.ptt_whisper.subprocess.run", return_value=fake_proc),
    ):
        devs = list_audio_input_devices()
    assert devs["ok"] is True
    assert devs["source"] == "system_profiler"
    by_name = {d["name"]: d for d in devs["devices"]}
    assert by_name["TASCAM Model 12"]["is_mixer"] is True
    assert by_name["Scarlett Solo USB"]["is_mixer"] is False
    assert devs["recommended_ptt_device"] == "Scarlett Solo USB"
