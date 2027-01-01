"""Tests for thread-safe AbletonOSC querying and `AbletonSessionManager`."""

from __future__ import annotations

import math
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bridge.ableton_session import (  # noqa: E402
    MONITOR_AUTO,
    MONITOR_OFF,
    STUDIO_TRACK_BLUEPRINT,
    AbletonSessionManager,
    volume_to_db,
)
from bridge.osc_client import AbletonOSCClient, decode_osc_packet, encode_osc_message  # noqa: E402


class MockAbletonOSCServer:
    """Minimal in-process UDP responder mimicking `ideoforms/AbletonOSC`."""

    def __init__(self, initial_tracks: int = 2) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.05)
        self._stop = threading.Event()
        self._ready = threading.Event()
        self.received: list[tuple[str, list[Any]]] = []
        self.stale_once = False

        self.tempo = 124.0
        self.is_playing = 0
        self.record_mode = 0
        self.session_record = 0
        self.metronome = 1
        self.loop = 0
        self.tracks: list[dict[str, Any]] = [
            {
                "name": f"Track {i + 1}",
                "arm": 0,
                "mute": 0,
                "solo": 0,
                "volume": 0.85,
                "color": 0x1CA3D8,
                "monitoring_state": 1,
                "input_routing_type": "Ext. In",
                "input_routing_channel": f"{i + 1}",
                "clips": [0, 0, 0, 0],
            }
            for i in range(initial_tracks)
        ]
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(timeout=1.0)

    def close(self) -> None:
        self._stop.set()
        self.sock.close()
        self._thread.join(timeout=1.0)

    def _serve(self) -> None:
        self._ready.set()
        while not self._stop.is_set():
            try:
                data, addr = self.sock.recvfrom(65535)
            except TimeoutError:
                continue
            except OSError:
                break
            osc_addr, args = decode_osc_packet(data)
            self.received.append((osc_addr, args))

            if self.stale_once and osc_addr == "/live/song/get/tempo":
                self.stale_once = False
                self.sock.sendto(encode_osc_message("/live/stale/packet", [999]), addr)

            reply = self._handle(osc_addr, args)
            if reply is not None:
                self.sock.sendto(encode_osc_message(osc_addr, reply), addr)

    def _handle(self, addr: str, args: list[Any]) -> list[Any] | None:
        if addr == "/live/application/get/version":
            return [12, 1]
        if addr == "/live/song/get/tempo":
            return [self.tempo]
        if addr == "/live/song/set/tempo" and args:
            self.tempo = float(args[0])
            return None
        if addr == "/live/song/get/is_playing":
            return [self.is_playing]
        if addr == "/live/song/start_playing":
            self.is_playing = 1
            return None
        if addr == "/live/song/stop_playing":
            self.is_playing = 0
            return None
        if addr == "/live/song/get/record_mode":
            return [self.record_mode]
        if addr == "/live/song/set/record_mode" and args:
            self.record_mode = int(args[0])
            return None
        if addr == "/live/song/get/session_record":
            return [self.session_record]
        if addr == "/live/song/get/metronome":
            return [self.metronome]
        if addr == "/live/song/set/metronome" and args:
            self.metronome = int(args[0])
            return None
        if addr == "/live/song/get/loop":
            return [self.loop]
        if addr == "/live/song/set/loop" and args:
            self.loop = int(args[0])
            return None
        if addr == "/live/song/get/num_tracks":
            return [len(self.tracks)]
        if addr == "/live/song/create_audio_track":
            self.tracks.append(
                {
                    "name": f"Audio {len(self.tracks) + 1}",
                    "arm": 0,
                    "mute": 0,
                    "solo": 0,
                    "volume": 0.85,
                    "color": 0x666666,
                    "monitoring_state": 1,
                    "input_routing_type": "Ext. In",
                    "input_routing_channel": "1/2",
                    "clips": [0, 0, 0, 0],
                }
            )
            return None
        if addr == "/live/song/create_midi_track":
            self.tracks.append(
                {
                    "name": f"MIDI {len(self.tracks) + 1}",
                    "arm": 0,
                    "mute": 0,
                    "solo": 0,
                    "volume": 0.85,
                    "color": 0x777777,
                    "monitoring_state": 1,
                    "input_routing_type": "All Ins",
                    "input_routing_channel": "All Channels",
                    "clips": [0, 0, 0, 0],
                }
            )
            return None
        if addr == "/live/song/get/track_data" and len(args) >= 2:
            start, end = int(args[0]), int(args[1])
            flat: list[Any] = []
            for idx in range(start, min(end, len(self.tracks))):
                t = self.tracks[idx]
                flat.extend([t["name"], t["arm"], t["mute"], t["solo"], t["volume"], t["color"]])
            return flat
        if addr == "/live/track/get/current_monitoring_state" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["monitoring_state"]]
        if addr == "/live/track/set/current_monitoring_state" and len(args) >= 2:
            self.tracks[int(args[0])]["monitoring_state"] = int(args[1])
            return None
        if addr == "/live/track/get/input_routing_channel" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["input_routing_channel"]]
        if addr == "/live/track/get/available_input_routing_types" and args:
            return [int(args[0]), "Ext. In", "Resampling", "No Input"]
        if addr == "/live/track/set/input_routing_type" and len(args) >= 2:
            self.tracks[int(args[0])]["input_routing_type"] = str(args[1])
            return None
        if addr == "/live/track/get/available_input_routing_channels" and args:
            return [int(args[0]), "1", "2", "3", "4", "5", "6", "7", "8", "7/8", "9/10", "11/12"]
        if addr == "/live/track/set/input_routing_channel" and len(args) >= 2:
            self.tracks[int(args[0])]["input_routing_channel"] = str(args[1])
            return None
        if addr == "/live/track/set/name" and len(args) >= 2:
            self.tracks[int(args[0])]["name"] = str(args[1])
            return None
        if addr == "/live/track/set/color" and len(args) >= 2:
            self.tracks[int(args[0])]["color"] = int(args[1])
            return None
        if addr == "/live/track/set/arm" and len(args) >= 2:
            self.tracks[int(args[0])]["arm"] = int(args[1])
            return None
        if addr == "/live/track/set/mute" and len(args) >= 2:
            self.tracks[int(args[0])]["mute"] = int(args[1])
            return None
        if addr == "/live/track/set/solo" and len(args) >= 2:
            self.tracks[int(args[0])]["solo"] = int(args[1])
            return None
        if addr == "/live/track/set/volume" and len(args) >= 2:
            self.tracks[int(args[0])]["volume"] = float(args[1])
            return None
        if addr == "/live/clip_slot/get/has_clip" and len(args) >= 2:
            t_idx, s_idx = int(args[0]), int(args[1])
            return [t_idx, s_idx, self.tracks[t_idx]["clips"][s_idx]]
        return None


def test_osc_query_ignores_stale_packet_and_is_thread_safe() -> None:
    mock_srv = MockAbletonOSCServer(initial_tracks=2)
    mock_srv.stale_once = True
    mock_srv.start()
    try:
        client = AbletonOSCClient(host="127.0.0.1", port=mock_srv.port, reply_port=0)
        res = client.query("/live/song/get/tempo", timeout=0.5)
        assert res["ok"] is True
        assert res["reply_address"] == "/live/song/get/tempo"
        assert math.isclose(res["reply"][0], 124.0, rel_tol=1e-5)

        errors: list[str] = []

        def _worker() -> None:
            for _ in range(5):
                r = client.query("/live/song/get/tempo", timeout=0.5)
                if not r["ok"] or not math.isclose(r["reply"][0], 124.0, rel_tol=1e-4):
                    errors.append(str(r))

        threads = [threading.Thread(target=_worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=3.0)
        assert errors == []
    finally:
        mock_srv.close()


def test_volume_to_db_curve() -> None:
    assert volume_to_db(0.85) == 0.0
    assert volume_to_db(1.0) == 6.0
    assert volume_to_db(0.0) == -70.0
    assert volume_to_db(0.5) < 0.0


def test_session_manager_live_sync_and_setup_tracks() -> None:
    mock_srv = MockAbletonOSCServer(initial_tracks=2)
    mock_srv.tracks[0]["clips"][0] = 1
    mock_srv.start()
    try:
        client = AbletonOSCClient(host="127.0.0.1", port=mock_srv.port, reply_port=0)
        mgr = AbletonSessionManager(client)

        initial = mgr.get_state(refresh_live=True)
        assert initial["ok"] is True
        assert initial["synced"] is True
        assert initial["osc_reachable"] is True
        assert math.isclose(initial["song"]["tempo"], 124.0, rel_tol=1e-4)
        assert len(initial["tracks"]) == 2
        assert initial["tracks"][0]["clips"][0]["has_clip"] is True

        setup = mgr.setup_studio_tracks(preset="vocal_guitar")
        assert setup["ok"] is True
        assert setup["live"] is True
        assert len(mock_srv.tracks) == len(STUDIO_TRACK_BLUEPRINT)
        assert mock_srv.tracks[0]["name"] == "1 Roland Piano"
        assert mock_srv.tracks[0]["monitoring_state"] == MONITOR_OFF
        assert mock_srv.tracks[0]["input_routing_type"] == "Ext. In"
        assert mock_srv.tracks[0]["input_routing_channel"] == "1"
        assert mock_srv.tracks[6]["input_routing_channel"] == "7"
        assert mock_srv.tracks[7]["name"] == "9/10 FX Send"
        assert mock_srv.tracks[7]["input_routing_channel"] == "9/10"
        assert mock_srv.tracks[7]["monitoring_state"] == MONITOR_OFF
        assert mock_srv.tracks[8]["name"] == "9 Drum Rack MIDI"
        assert mock_srv.tracks[8]["monitoring_state"] == MONITOR_AUTO
        assert mock_srv.tracks[3]["arm"] == 1
        assert mock_srv.tracks[5]["arm"] == 1
        assert mock_srv.tracks[6]["arm"] == 1
        assert mock_srv.tracks[0]["arm"] == 0
        assert mock_srv.tracks[2]["arm"] == 0

        # Mute polarity check (mute=1 means muted in Ableton LOM).
        upd = mgr.update_track({"action": "set", "track_index": 2, "mute": True, "volume": 0.6})
        assert upd["ok"] is True
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline and mock_srv.tracks[2]["mute"] != 1:
            time.sleep(0.01)
        assert mock_srv.tracks[2]["mute"] == 1
        assert math.isclose(mock_srv.tracks[2]["volume"], 0.6, rel_tol=1e-3)

        # Validation error checks.
        with pytest.raises(ValueError):
            mgr.update_track({"action": "set", "track_index": 99, "mute": True})
        with pytest.raises(ValueError):
            mgr.update_track({"action": "set", "track_index": 0, "monitoring_state": 5})
        with pytest.raises(ValueError):
            mgr.control_transport({"action": "unknown_action"})
    finally:
        mock_srv.close()


def test_session_manager_offline_shadow_state() -> None:
    client = AbletonOSCClient(dry_run=True)
    mgr = AbletonSessionManager(client)

    st = mgr.get_state(refresh_live=True)
    assert st["ok"] is True
    assert st["synced"] is False
    assert st["osc_reachable"] is False
    assert len(st["tracks"]) == 9

    res_preset = mgr.apply_preset("print_loops_fx")
    assert res_preset["ok"] is True
    tracks = res_preset["state"]["tracks"]
    assert tracks[7]["arm"] is True
    assert tracks[0]["arm"] is False

    res_clip = mgr.control_transport({"action": "fire_clip", "track_index": 7, "clip_slot": 0})
    assert res_clip["state"]["song"]["is_playing"] is True
    assert res_clip["state"]["tracks"][7]["clips"][0]["is_recording"] is True

    res_stop = mgr.control_transport({"action": "stop"})
    assert res_stop["state"]["song"]["is_playing"] is False
    assert res_stop["state"]["tracks"][7]["clips"][0]["is_recording"] is False


def test_duplicate_track_consistent_naming_prefix_rename_and_role_presets() -> None:
    client = AbletonOSCClient(dry_run=True)
    mgr = AbletonSessionManager(client)

    # Duplicate Roland Piano (index 0) twice -> side-by-side layers with consistent prefix & routing.
    d1 = mgr.duplicate_track(0)
    assert d1["ok"] is True
    assert d1["created_index"] == 1
    assert d1["created_name"] == "1 Roland Piano · 2"
    t1 = d1["state"]["tracks"][1]
    assert t1["role_id"] == "ch1_piano"
    assert t1["base_name"] == "1 Roland Piano"
    assert t1["layer"] == 2
    assert t1["ext_in"] == "1"
    assert t1["monitoring_state"] == MONITOR_OFF
    assert t1["arm"] is True
    assert t1["color"] == "#1ca3d8"

    d2 = mgr.duplicate_track(0)
    assert d2["created_index"] == 2
    assert d2["created_name"] == "1 Roland Piano · 3"

    # Rename layer 2 suffix with keep_prefix=True -> keeps "1 Roland Piano · " prefix.
    renamed = mgr.update_track({"action": "set", "track_index": 1, "name": "Strings", "keep_prefix": True})
    assert renamed["state"]["tracks"][1]["name"] == "1 Roland Piano · Strings"
    assert renamed["state"]["tracks"][1]["base_name"] == "1 Roland Piano"

    # Duplicate again -> skips existing names cleanly.
    d3 = mgr.duplicate_track(0)
    assert d3["created_name"] == "1 Roland Piano · 4"

    # Duplicate 6 Mic 1 -> must NOT collide with 7 Mic 2 or turn into "6 Mic 2".
    mic_idx = mgr.find_role_track_index("ch6_mic1")
    d_mic = mgr.duplicate_track(mic_idx)
    assert d_mic["created_name"] == "6 Mic 1 · 2"

    # Role-aware presets arm ALL Roland Piano layers and skip shifted Casio/Bass properly.
    syn = mgr.apply_preset("synths_keys")
    armed_names = [t["name"] for t in syn["state"]["tracks"] if t["arm"]]
    assert "1 Roland Piano" in armed_names
    assert "1 Roland Piano · Strings" in armed_names
    assert "1 Roland Piano · 3" in armed_names
    assert "1 Roland Piano · 4" in armed_names
    assert "2 Casio Keyboard" in armed_names
    assert "3 Korg minilogue" in armed_names
    assert "5 Bass" not in armed_names

    # Drum Rack target index shifts cleanly!
    assert mgr.find_role_track_index("midi_drums") == len(syn["state"]["tracks"]) - 1

    # include_clips=True sends /live/song/duplicate_track and copies clip slots.
    mgr.control_transport({"action": "fire_clip", "track_index": 0, "clip_slot": 0})
    d_clips = mgr.duplicate_track(0, include_clips=True)
    assert d_clips["created_index"] == 1
    assert any(r["address"] == "/live/song/duplicate_track" for r in d_clips["osc_results"])
    assert d_clips["state"]["tracks"][1]["clips"][0]["has_clip"] is True

