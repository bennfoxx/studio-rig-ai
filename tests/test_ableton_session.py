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
    """Strict UDP responder mimicking upstream `ideoforms/AbletonOSC` quirks and error paths."""

    def __init__(self, initial_tracks: int = 2, midi_first_default: bool = False) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.05)
        self._stop = threading.Event()
        self._ready = threading.Event()
        self.received: list[tuple[str, list[Any]]] = []
        self.errors_emitted: list[str] = []
        self.stale_once = False

        self.tempo = 124.0
        self.is_playing = 0
        self.record_mode = 0
        self.session_record = 0
        self.metronome = 1
        self.loop = 0
        self.signature_numerator = 4
        self.signature_denominator = 4
        self.current_song_time = 0.0
        self.scenes: list[str] = ["Scene 1", "Scene 2", "Scene 3", "Scene 4"]
        if midi_first_default:
            # Mirror Ableton Live 11/12 factory default Live Set: 1-MIDI, 2-MIDI, 3-Audio, 4-Audio.
            self.tracks: list[dict[str, Any]] = [
                self._make_track("1-MIDI", is_midi=True, has_audio_output=False),
                self._make_track("2-MIDI", is_midi=True, has_audio_output=False),
                self._make_track("3-Audio", is_midi=False, ch="1/2"),
                self._make_track("4-Audio", is_midi=False, ch="1/2"),
            ]
        else:
            self.tracks = [
                self._make_track(f"Track {i + 1}", is_midi=False, ch=f"{i + 1}")
                for i in range(initial_tracks)
            ]
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _make_track(
        self,
        name: str,
        is_midi: bool = False,
        ch: str = "1/2",
        has_audio_output: bool = True,
    ) -> dict[str, Any]:
        return {
            "name": name,
            "arm": 0,
            "mute": 0,
            "solo": 0,
            "volume": 0.85,
            "panning": 0.0,
            "color": 0x1CA3D8 if not is_midi else 0xC98A2C,
            "can_be_armed": 1,
            "has_audio_input": 0 if is_midi else 1,
            "has_audio_output": 1 if has_audio_output else 0,
            "has_midi_input": 1 if is_midi else 0,
            "is_foldable": 0,
            "playing_slot_index": -1,
            "fired_slot_index": -1,
            "output_meter_left": 0.0,
            "output_meter_right": 0.0,
            "monitoring_state": 1,
            "input_routing_type": "All Ins" if is_midi else "Ext. In",
            "input_routing_channel": "All Channels" if is_midi else ch,
            "clips": [None] * len(self.scenes),
            "clip_recs": [0] * len(self.scenes),
            "clip_colors": [None] * len(self.scenes),
        }

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(timeout=1.0)

    def close(self) -> None:
        self._stop.set()
        self.sock.close()
        self._thread.join(timeout=1.0)

    def _emit_error(self, msg: str, addr: tuple[str, int]) -> None:
        self.errors_emitted.append(msg)
        self.sock.sendto(encode_osc_message("/live/error", [msg]), addr)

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

            reply = self._handle(osc_addr, args, addr)
            if reply is not None:
                self.sock.sendto(encode_osc_message(osc_addr, reply), addr)

    def _handle(self, addr: str, args: list[Any], remote_addr: tuple[str, int]) -> list[Any] | None:
        if addr == "/live/test":
            return ["ok"]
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
        if addr == "/live/song/set/session_record" and args:
            self.session_record = int(args[0])
            return None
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
        if addr == "/live/song/get/signature_numerator":
            return [self.signature_numerator]
        if addr == "/live/song/get/signature_denominator":
            return [self.signature_denominator]
        if addr == "/live/song/get/current_song_time":
            return [self.current_song_time]
        if addr == "/live/song/get/num_tracks":
            return [len(self.tracks)]
        if addr == "/live/song/get/num_scenes":
            return [len(self.scenes)]
        if addr == "/live/song/get/scenes/name":
            return list(self.scenes)
        if addr == "/live/song/create_scene":
            idx = int(args[0]) if args else -1
            name = f"Scene {len(self.scenes) + 1}"
            if idx < 0 or idx >= len(self.scenes):
                self.scenes.append(name)
            else:
                self.scenes.insert(idx, name)
            for t in self.tracks:
                t["clips"].append(None)
                t["clip_recs"].append(0)
                t["clip_colors"].append(None)
            return None
        if addr == "/live/song/delete_scene" and args:
            s_idx = int(args[0])
            if 0 <= s_idx < len(self.scenes):
                del self.scenes[s_idx]
                for t in self.tracks:
                    del t["clips"][s_idx]
                    del t["clip_recs"][s_idx]
                    del t["clip_colors"][s_idx]
            return None
        if addr == "/live/scene/set/name" and len(args) >= 2:
            s_idx = int(args[0])
            if 0 <= s_idx < len(self.scenes):
                self.scenes[s_idx] = str(args[1])
            return None
        if addr == "/live/song/create_audio_track":
            idx = int(args[0]) if args else -1
            new_t = self._make_track(f"Audio {len(self.tracks) + 1}", is_midi=False, ch="1/2")
            if idx < 0 or idx >= len(self.tracks):
                self.tracks.append(new_t)
            else:
                self.tracks.insert(idx, new_t)
            return None
        if addr == "/live/song/create_midi_track":
            idx = int(args[0]) if args else -1
            new_t = self._make_track(f"MIDI {len(self.tracks) + 1}", is_midi=True, has_audio_output=False)
            if idx < 0 or idx >= len(self.tracks):
                self.tracks.append(new_t)
            else:
                self.tracks.insert(idx, new_t)
            return None
        if addr == "/live/song/delete_track" and args:
            idx = int(args[0])
            if 0 <= idx < len(self.tracks):
                del self.tracks[idx]
            return None
        if addr == "/live/song/get/track_data" and len(args) >= 2:
            start, end, *props = args
            # Enforce real upstream AbletonOSC crashes!
            for p in props:
                if p in ("track.volume", "track.panning"):
                    self._emit_error(f"AttributeError: 'Track' object has no attribute '{p.split('.')[1]}'", remote_addr)
                    return None
            flat: list[Any] = []
            for idx in range(int(start), min(int(end), len(self.tracks))):
                t = self.tracks[idx]
                for p in props:
                    obj, prop_name = str(p).split(".")
                    if obj == "track":
                        if prop_name == "arm" and not t["can_be_armed"]:
                            self._emit_error("RuntimeError: Track cannot be armed", remote_addr)
                            return None
                        if prop_name in ("output_meter_left", "output_meter_right") and not t["has_audio_output"]:
                            self._emit_error(f"RuntimeError: {prop_name} invalid for MIDI track", remote_addr)
                            return None
                        flat.append(t[prop_name])
                    elif obj == "clip":
                        if prop_name == "name":
                            flat.extend(t["clips"])
                        elif prop_name == "is_recording":
                            flat.extend(t["clip_recs"])
                        elif prop_name == "color":
                            flat.extend(t["clip_colors"])
            return flat
        if addr == "/live/track/get/volume" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["volume"]]
        if addr == "/live/track/get/panning" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["panning"]]
        if addr == "/live/track/get/arm" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["arm"]]
        if addr == "/live/track/get/output_meter_left" and args:
            idx = int(args[0])
            if not self.tracks[idx]["has_audio_output"]:
                self._emit_error("RuntimeError: output_meter_left invalid for track without audio output", remote_addr)
                return None
            return [idx, self.tracks[idx]["output_meter_left"]]
        if addr == "/live/track/get/output_meter_right" and args:
            idx = int(args[0])
            if not self.tracks[idx]["has_audio_output"]:
                self._emit_error("RuntimeError: output_meter_right invalid for track without audio output", remote_addr)
                return None
            return [idx, self.tracks[idx]["output_meter_right"]]
        if addr == "/live/track/get/current_monitoring_state" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["monitoring_state"]]
        if addr == "/live/track/set/current_monitoring_state" and len(args) >= 2:
            self.tracks[int(args[0])]["monitoring_state"] = int(args[1])
            return None
        if addr == "/live/track/get/input_routing_type" and args:
            idx = int(args[0])
            return [idx, self.tracks[idx]["input_routing_type"]]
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
        if addr == "/live/track/set/panning" and len(args) >= 2:
            self.tracks[int(args[0])]["panning"] = float(args[1])
            return None
        if addr == "/live/track/delete_clip" and len(args) >= 2:
            t_idx, s_idx = int(args[0]), int(args[1])
            self.tracks[t_idx]["clips"][s_idx] = None
            return None
        if addr == "/live/clip_slot/get/has_clip" and len(args) >= 2:
            t_idx, s_idx = int(args[0]), int(args[1])
            return [t_idx, s_idx, 1 if self.tracks[t_idx]["clips"][s_idx] is not None else 0]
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
    mock_srv.tracks[0]["clips"][0] = "Intro"
    mock_srv.tracks[0]["output_meter_left"] = 0.62
    mock_srv.tracks[0]["output_meter_right"] = 0.58
    mock_srv.start()
    try:
        client = AbletonOSCClient(host="127.0.0.1", port=mock_srv.port, reply_port=0)
        mgr = AbletonSessionManager(client)

        initial = mgr.get_state(refresh_live=True)
        assert initial["ok"] is True
        assert initial["synced"] is True
        assert initial["osc_reachable"] is True
        assert mock_srv.errors_emitted == []
        assert math.isclose(initial["song"]["tempo"], 124.0, rel_tol=1e-4)
        assert len(initial["tracks"]) == 2
        # Never mislabel unrelated Ableton tracks as Model 12 blueprint roles.
        assert initial["tracks"][0]["role_id"] is None
        assert initial["tracks"][0]["clips"][0]["has_clip"] is True
        assert initial["tracks"][0]["clips"][0]["name"] == "Intro"
        assert math.isclose(initial["tracks"][0]["meter_left"], 0.62, rel_tol=1e-3)
        assert math.isclose(initial["tracks"][0]["meter_right"], 0.58, rel_tol=1e-3)

        # Verify /live/error fast fail when querying invalid track.volume in track_data.
        bad_res = client.query("/live/song/get/track_data", [0, 1, "track.volume"], timeout=0.4)
        assert bad_res["ok"] is False
        assert "ableton_osc_error" in (bad_res["error"] or "")
        assert client.last_osc_error is not None
        mock_srv.errors_emitted.clear()

        setup = mgr.setup_studio_tracks(preset="vocal_guitar")
        assert setup["ok"] is True
        assert setup["live"] is True
        assert mock_srv.errors_emitted == []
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
        upd = mgr.update_track({"action": "set", "track_index": 2, "mute": True, "volume": 0.6, "panning": -0.5})
        assert upd["ok"] is True
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline and not (
            mock_srv.tracks[2]["mute"] == 1
            and math.isclose(mock_srv.tracks[2]["volume"], 0.6, rel_tol=1e-3)
            and math.isclose(mock_srv.tracks[2]["panning"], -0.5, rel_tol=1e-3)
        ):
            time.sleep(0.01)
        assert mock_srv.tracks[2]["mute"] == 1
        assert math.isclose(mock_srv.tracks[2]["volume"], 0.6, rel_tol=1e-3)
        assert math.isclose(mock_srv.tracks[2]["panning"], -0.5, rel_tol=1e-3)

        # Validation error checks.
        with pytest.raises(ValueError):
            mgr.update_track({"action": "set", "track_index": 99, "mute": True})
        with pytest.raises(ValueError):
            mgr.update_track({"action": "set", "track_index": 0, "monitoring_state": 5})
        with pytest.raises(ValueError):
            mgr.control_transport({"action": "unknown_action"})
    finally:
        mock_srv.close()


def test_midi_first_default_set_and_start_new_session_guard() -> None:
    mock_srv = MockAbletonOSCServer(midi_first_default=True)
    mock_srv.tracks[2]["clips"][0] = "Idea"
    mock_srv.start()
    try:
        client = AbletonOSCClient(host="127.0.0.1", port=mock_srv.port, reply_port=0)
        mgr = AbletonSessionManager(client)

        # Initial sync on a MIDI-first default Live Set must NEVER crash on MIDI track output meters!
        st = mgr.get_state(refresh_live=True)
        assert st["ok"] is True
        assert mock_srv.errors_emitted == []
        assert st["tracks"][0]["kind"] == "midi"
        assert st["tracks"][0]["has_audio_output"] is False
        assert st["tracks"][0]["meter_left"] == 0.0

        # Non-destructive setup inserts real Audio tracks at indices 0..7 rather than renaming 1-MIDI/2-MIDI.
        mgr.setup_studio_tracks(preset="full_band")
        assert mock_srv.errors_emitted == []
        for idx in range(8):
            assert mock_srv.tracks[idx]["has_audio_input"] == 1
        assert mock_srv.tracks[8]["has_midi_input"] == 1
        assert mock_srv.tracks[0]["name"] == "1 Roland Piano"

        # start_new_session refuses to wipe existing clips without force_clear=True.
        blocked = mgr.start_new_session(preset="full_band", force_clear=False)
        assert blocked["ok"] is False
        assert blocked["needs_confirm"] is True
        assert blocked["clip_count"] == 1

        # With force_clear=True, resets to an exact clean 9-track Model 12 set + 4 named scenes.
        fresh = mgr.start_new_session(preset="vocal_guitar", tempo=112.0, force_clear=True)
        assert fresh["ok"] is True
        assert fresh["live"] is True
        assert mock_srv.errors_emitted == []
        assert len(mock_srv.tracks) == 9
        for idx in range(8):
            assert mock_srv.tracks[idx]["has_audio_input"] == 1
        assert mock_srv.tracks[8]["has_midi_input"] == 1
        assert mock_srv.scenes == ["1 · Groove", "2 · Verse", "3 · Chorus", "4 · Takes"]
        assert math.isclose(mock_srv.tempo, 112.0, rel_tol=1e-3)
        assert mock_srv.tracks[3]["arm"] == 1
        assert mock_srv.tracks[0]["arm"] == 0

        # /live/test two-way ping works.
        tp = client.test_ping(timeout=0.4)
        assert tp["ok"] is True
        assert tp["test_ok"] is True
        assert tp["version"] == "12.1"
    finally:
        mock_srv.close()


def test_ableton_installer_helpers_and_redaction(tmp_path: Path) -> None:
    from unittest import mock

    from bridge import ableton_installer as inst

    home = str(Path.home())
    assert home not in inst._redact_home(f"{home}/Music/Ableton/Log.txt")
    assert inst._redact_home("/Users/adam/Music/Ableton/Log.txt") == "~/Music/Ableton/Log.txt"

    # Mock staged AbletonOSC directory copy + install_or_repair_ableton_osc into tmp_path.
    fake_stage = tmp_path / "stage"
    (fake_stage / "abletonosc").mkdir(parents=True)
    (fake_stage / "__init__.py").write_text("# init", encoding="utf-8")
    (fake_stage / "manager.py").write_text("# mgr", encoding="utf-8")
    (fake_stage / "abletonosc" / "song.py").write_text("# song", encoding="utf-8")
    rs_target = tmp_path / "Remote Scripts"
    old_logs = rs_target / "AbletonOSC" / "logs"
    old_logs.mkdir(parents=True)
    (old_logs / "abletonosc.log").write_text("existing log line\n", encoding="utf-8")

    with mock.patch("bridge.ableton_installer._stage_ableton_osc", return_value=(fake_stage, "mock")):
        res = inst.install_or_repair_ableton_osc(target_dirs=[rs_target])
    assert res["ok"] is True
    assert res["method"] == "mock"
    assert (rs_target / "AbletonOSC" / "__init__.py").is_file()
    assert (rs_target / "AbletonOSC" / "logs" / "abletonosc.log").read_text(encoding="utf-8") == "existing log line\n"

    # Verify launch_ableton_live calls `open -a` safely.
    fake_app = Path("/Applications/Ableton Live 12 Suite.app")
    dry_osc = AbletonOSCClient(dry_run=True)
    with (
        mock.patch("bridge.ableton_installer.find_ableton_apps", return_value=[fake_app]),
        mock.patch("bridge.ableton_installer.find_ableton_remote_script_dirs", return_value={
            "default_remote_scripts_dir": rs_target,
            "user_libraries": [tmp_path],
            "custom_remote_scripts_dirs": [],
            "writable_app_bundle_dirs": [],
            "all_dirs": [rs_target],
        }),
        mock.patch("bridge.ableton_installer.is_ableton_running", return_value=False),
        mock.patch("bridge.ableton_installer.find_studio_template_als", return_value=None),
        mock.patch("bridge.ableton_installer.subprocess.run", return_value=mock.Mock(returncode=0, stdout="", stderr="")) as mrun,
    ):
        launch_res = inst.launch_ableton_live(dry_osc, wait_for_osc=False)
    assert launch_res["ok"] is True
    assert launch_res["launched"] is True
    assert launch_res["app"] == "Ableton Live 12 Suite.app"
    assert any(call.args and call.args[0] == ["open", "-a", str(fake_app)] for call in mrun.call_args_list)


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

