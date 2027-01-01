"""Two-way Ableton Live session state, shadow rig, Model 12 track builder, and presets.

Communicates over `AbletonOSCClient` (pure Python stdlib UDP OSC 1.0). When Ableton Live
is closed or running with `--dry-run`, the manager maintains a consistent shadow session
so the console UI, track setup, presets, and clip triggers remain fully interactive.
"""

from __future__ import annotations

import copy
import math
import re
import threading
import time
from typing import Any

from .osc_client import AbletonOSCClient

MONITOR_IN = 0
MONITOR_AUTO = 1
MONITOR_OFF = 2

UNITY_VOLUME = 0.85  # ~0.0 dB in Ableton Live fader law
DEFAULT_NUM_SCENES = 4
MAX_VISIBLE_SCENES = 8

# Safe properties for `/live/song/get/track_data`.
# NOTE: NEVER include `track.volume` (lives on mixer_device.volume), `track.arm`
# (throws RuntimeError on Group tracks), or `track.output_meter_left`/`right`
# (throws RuntimeError on pure MIDI tracks with `has_audio_output == False`).
SAFE_TRACK_DATA_PROPS: tuple[str, ...] = (
    "track.name",
    "track.mute",
    "track.solo",
    "track.color",
    "track.can_be_armed",
    "track.has_audio_input",
    "track.has_audio_output",
    "track.has_midi_input",
    "track.is_foldable",
    "track.playing_slot_index",
    "track.fired_slot_index",
    "clip.name",
    "clip.is_recording",
    "clip.color",
)

DEFAULT_SCENE_NAMES: tuple[str, ...] = (
    "1 · Groove",
    "2 · Verse",
    "3 · Chorus",
    "4 · Takes",
)

STUDIO_TRACK_BLUEPRINT: tuple[dict[str, Any], ...] = (
    {
        "index": 0,
        "role_id": "ch1_piano",
        "name": "1 Roland Piano",
        "short": "CH 1",
        "subtitle": "Roland Piano",
        "kind": "audio",
        "ext_in": "1",
        "color": "#1ca3d8",
        "color_int": 0x1CA3D8,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "on",
        "aux1_role": "free",
    },
    {
        "index": 1,
        "role_id": "ch2_casio",
        "name": "2 Casio Keyboard",
        "short": "CH 2",
        "subtitle": "Casio Keys",
        "kind": "audio",
        "ext_in": "2",
        "color": "#7cb324",
        "color_int": 0x7CB324,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "free",
        "aux1_role": "on",
    },
    {
        "index": 2,
        "role_id": "ch3_minilogue",
        "name": "3 Korg minilogue",
        "short": "CH 3",
        "subtitle": "minilogue",
        "kind": "audio",
        "ext_in": "3",
        "color": "#d4488b",
        "color_int": 0xD4488B,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "free",
        "aux1_role": "on",
    },
    {
        "index": 3,
        "role_id": "ch4_guitar",
        "name": "4 Guitar",
        "short": "CH 4",
        "subtitle": "Guitar",
        "kind": "audio",
        "ext_in": "4",
        "color": "#e67e35",
        "color_int": 0xE67E35,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "on",
        "aux1_role": "on",
    },
    {
        "index": 4,
        "role_id": "ch5_bass",
        "name": "5 Bass",
        "short": "CH 5",
        "subtitle": "Bass",
        "kind": "audio",
        "ext_in": "5",
        "color": "#d9a520",
        "color_int": 0xD9A520,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "on",
        "aux1_role": "free",
    },
    {
        "index": 5,
        "role_id": "ch6_mic1",
        "name": "6 Mic 1",
        "short": "CH 6",
        "subtitle": "Mic 1 (SM58)",
        "kind": "audio",
        "ext_in": "6",
        "color": "#e04f3e",
        "color_int": 0xE04F3E,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "free",
        "aux1_role": "on",
    },
    {
        "index": 6,
        "role_id": "ch7_mic2",
        "name": "7 Mic 2",
        "short": "CH 7",
        "subtitle": "Mic 2 (SM57)",
        "kind": "audio",
        "ext_in": "7",
        "color": "#c95b42",
        "color_int": 0xC95B42,
        "default_arm": True,
        "default_monitor": MONITOR_OFF,
        "sub_role": "free",
        "aux1_role": "on",
    },
    {
        "index": 7,
        "role_id": "ch9_10_fx",
        "name": "9/10 FX Send",
        "short": "CH 9/10",
        "subtitle": "FX / Loop Bus",
        "kind": "audio",
        "ext_in": "9/10",
        "color": "#18a974",
        "color_int": 0x18A974,
        "default_arm": False,
        "default_monitor": MONITOR_OFF,
        "sub_role": "lock",
        "aux1_role": "lock",
    },
    {
        "index": 8,
        "role_id": "midi_drums",
        "name": "9 Drum Rack MIDI",
        "short": "TRK 9",
        "subtitle": "Drum Rack",
        "kind": "midi",
        "ext_in": "All Ins",
        "color": "#c98a2c",
        "color_int": 0xC98A2C,
        "default_arm": False,
        "default_monitor": MONITOR_AUTO,
        "sub_role": "na",
        "aux1_role": "na",
    },
)

SESSION_PRESETS: dict[str, dict[str, Any]] = {
    "full_band": {
        "id": "full_band",
        "label": "Full Band",
        "armed": [0, 1, 2, 3, 4, 5, 6],
        "roles": ("ch1_piano", "ch2_casio", "ch3_minilogue", "ch4_guitar", "ch5_bass", "ch6_mic1", "ch7_mic2"),
        "metronome": True,
    },
    "vocal_guitar": {
        "id": "vocal_guitar",
        "label": "Guitar + Mics",
        "armed": [3, 5, 6],
        "roles": ("ch4_guitar", "ch6_mic1", "ch7_mic2"),
        "metronome": True,
    },
    "synths_keys": {
        "id": "synths_keys",
        "label": "Keys + Synths",
        "armed": [0, 1, 2],
        "roles": ("ch1_piano", "ch2_casio", "ch3_minilogue"),
        "metronome": True,
    },
    "print_loops_fx": {
        "id": "print_loops_fx",
        "label": "Print FX (9/10)",
        "armed": [7],
        "roles": ("ch9_10_fx",),
        "metronome": False,
    },
    "beatbox_drums": {
        "id": "beatbox_drums",
        "label": "Beatbox → Drums",
        "armed": [5, 8],
        "roles": ("ch6_mic1", "midi_drums"),
        "metronome": True,
    },
    "disarm_all": {
        "id": "disarm_all",
        "label": "Disarm All",
        "armed": [],
        "roles": (),
        "metronome": None,
    },
}

_BP_BY_ROLE: dict[str, dict[str, Any]] = {bp["role_id"]: bp for bp in STUDIO_TRACK_BLUEPRINT}
_BP_PREFIX_MATCHES: tuple[tuple[str, dict[str, Any]], ...] = tuple(
    (prefix, STUDIO_TRACK_BLUEPRINT[idx])
    for idx, prefix in (
        (0, "1 roland"),
        (1, "2 casio"),
        (2, "3 korg"),
        (3, "4 guitar"),
        (4, "5 bass"),
        (5, "6 mic 1"),
        (6, "7 mic 2"),
        (7, "9/10 fx"),
        (8, "9 drum"),
    )
)
_LAYER_SEP = " · "
_LEADING_CH_RE = re.compile(r"^\d+(?:/\d+)?\s+")


def infer_track_family(
    name: str,
    fallback_track: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Infer blueprint `role_id`, `base_name`, layer number, and bus safety metadata from a track name."""
    raw = str(name or "").strip()
    if not raw:
        return None
    if _LAYER_SEP in raw:
        stem, suffix = raw.split(_LAYER_SEP, 1)
        stem = stem.strip()
        suffix = suffix.strip()
        layer = int(suffix) if suffix.isdigit() else 2
    else:
        stem = raw
        layer = 1

    low_stem = stem.lower()
    matched_bp: dict[str, Any] | None = None
    for bp in STUDIO_TRACK_BLUEPRINT:
        if low_stem == bp["name"].lower():
            matched_bp = bp
            break
    if matched_bp is None:
        for prefix, bp in _BP_PREFIX_MATCHES:
            if low_stem.startswith(prefix):
                matched_bp = bp
                break

    if matched_bp is not None:
        return {
            "role_id": matched_bp["role_id"],
            "base_name": matched_bp["name"],
            "short": matched_bp["short"],
            "subtitle": matched_bp["subtitle"],
            "kind": matched_bp["kind"],
            "ext_in": matched_bp["ext_in"],
            "color": matched_bp["color"],
            "color_int": matched_bp["color_int"],
            "sub_role": matched_bp["sub_role"],
            "aux1_role": matched_bp["aux1_role"],
            "layer": layer,
        }

    if fallback_track and _LAYER_SEP in raw:
        return {
            "role_id": fallback_track.get("role_id"),
            "base_name": stem,
            "layer": layer,
        }
    return None

_EXTRA_TRACK_PALETTE: tuple[int, ...] = (
    0x5A8F7B,
    0x6A7FDB,
    0xB56576,
    0x8AB17D,
    0xD4A373,
    0x4EA8DE,
)


def volume_to_db(volume: float) -> float:
    """Convert Ableton normalized track volume (0.0..1.0, 0.85 ≈ 0 dB) to dB."""
    v = max(0.0, min(1.0, float(volume)))
    if v <= 1e-4:
        return -70.0
    if v >= UNITY_VOLUME:
        return round(((v - UNITY_VOLUME) / (1.0 - UNITY_VOLUME)) * 6.0, 1)
    db = 20.0 * math.log10(v / UNITY_VOLUME) * 1.45
    return round(max(-70.0, db), 1)


def _int_to_hex_color(color_val: Any, fallback: str = "#6c7689") -> str:
    if isinstance(color_val, str) and color_val.startswith("#") and len(color_val) == 7:
        return color_val
    try:
        num = int(color_val) & 0xFFFFFF
        return f"#{num:06x}"
    except (TypeError, ValueError):
        return fallback


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return int(val) != 0
    if isinstance(val, str):
        return val.strip().lower() in ("1", "true", "yes", "on")
    return False


def _strip_track_prefix(reply: list[Any], track_idx: int) -> list[Any]:
    """AbletonOSC prefixes `/live/track/get/*` replies with `[track_idx, ...]`."""
    if len(reply) >= 2 and isinstance(reply[0], int) and reply[0] == track_idx:
        return reply[1:]
    return reply


def _strip_slot_prefix(reply: list[Any], track_idx: int, slot_idx: int) -> list[Any]:
    """AbletonOSC prefixes `/live/clip_slot/get/*` replies with `[track_idx, slot_idx, ...]`."""
    if (
        len(reply) >= 3
        and isinstance(reply[0], int)
        and isinstance(reply[1], int)
        and reply[0] == track_idx
        and reply[1] == slot_idx
    ):
        return reply[2:]
    return reply


def _build_default_clips(num_scenes: int) -> list[dict[str, Any]]:
    return [
        {
            "index": s,
            "has_clip": False,
            "is_playing": False,
            "is_triggered": False,
            "is_recording": False,
            "name": "",
            "color": None,
        }
        for s in range(num_scenes)
    ]


def _blueprint_to_track(bp: dict[str, Any], num_scenes: int) -> dict[str, Any]:
    return {
        "index": bp["index"],
        "role_id": bp["role_id"],
        "base_name": bp["name"],
        "layer": 1,
        "name": bp["name"],
        "short": bp["short"],
        "subtitle": bp["subtitle"],
        "kind": bp["kind"],
        "can_be_armed": bp["kind"] != "group",
        "has_audio_output": True,
        "ext_in": bp["ext_in"],
        "input_routing_type": "All Ins" if bp["kind"] == "midi" else "Ext. In",
        "input_routing_channel": bp["ext_in"],
        "available_input_routing_channels": [],
        "color": bp["color"],
        "color_int": bp["color_int"],
        "arm": bool(bp["default_arm"]),
        "mute": False,
        "solo": False,
        "volume": UNITY_VOLUME,
        "volume_db": 0.0,
        "panning": 0.0,
        "meter_left": 0.0,
        "meter_right": 0.0,
        "monitoring_state": int(bp["default_monitor"]),
        "sub_role": bp["sub_role"],
        "aux1_role": bp["aux1_role"],
        "clips": _build_default_clips(num_scenes),
    }


def _make_extra_track(
    index: int,
    kind: str = "audio",
    name: str | None = None,
    arm: bool = False,
    num_scenes: int = DEFAULT_NUM_SCENES,
) -> dict[str, Any]:
    color_int = _EXTRA_TRACK_PALETTE[index % len(_EXTRA_TRACK_PALETTE)]
    is_midi = kind == "midi"
    is_group = kind == "group"
    default_name = name or (
        f"Group {index + 1}" if is_group else (f"MIDI Track {index + 1}" if is_midi else f"Audio Track {index + 1}")
    )
    return {
        "index": index,
        "role_id": None,
        "base_name": default_name,
        "layer": 1,
        "name": default_name,
        "short": "GRP" if is_group else ("MIDI" if is_midi else f"TRK {index + 1}"),
        "subtitle": "GROUP" if is_group else ("MIDI" if is_midi else "AUDIO"),
        "kind": "group" if is_group else ("midi" if is_midi else "audio"),
        "can_be_armed": not is_group,
        "has_audio_output": not is_midi,
        "ext_in": "All Ins" if is_midi else ("" if is_group else "Ext. In"),
        "input_routing_type": "All Ins" if is_midi else ("" if is_group else "Ext. In"),
        "input_routing_channel": "All Ins" if is_midi else "",
        "available_input_routing_channels": [],
        "color": _int_to_hex_color(color_int),
        "color_int": color_int,
        "arm": False if is_group else bool(arm),
        "mute": False,
        "solo": False,
        "volume": UNITY_VOLUME,
        "volume_db": 0.0,
        "panning": 0.0,
        "meter_left": 0.0,
        "meter_right": 0.0,
        "monitoring_state": MONITOR_AUTO if is_midi else MONITOR_OFF,
        "sub_role": "na" if (is_midi or is_group) else "free",
        "aux1_role": "na" if (is_midi or is_group) else "free",
        "clips": _build_default_clips(num_scenes),
    }


class AbletonSessionManager:
    """Thread-safe 2-way Ableton Live state manager backed by AbletonOSC UDP queries."""

    def __init__(
        self,
        osc_client: AbletonOSCClient,
        num_scenes: int = DEFAULT_NUM_SCENES,
    ) -> None:
        self.osc = osc_client
        self.num_scenes = int(num_scenes)
        self._lock = threading.RLock()
        self._song: dict[str, Any] = {
            "tempo": 130.0,
            "is_playing": False,
            "record_mode": False,
            "session_record": False,
            "metronome": True,
            "loop": False,
            "count_in": 2,
            "time_signature": "4/4",
            "current_song_time": 0.0,
        }
        self._scenes: list[dict[str, Any]] = [
            {"index": i, "name": DEFAULT_SCENE_NAMES[i] if i < len(DEFAULT_SCENE_NAMES) else f"Scene {i + 1}"}
            for i in range(self.num_scenes)
        ]
        self._tracks: list[dict[str, Any]] = [
            _blueprint_to_track(bp, self.num_scenes) for bp in STUDIO_TRACK_BLUEPRINT
        ]
        self._active_preset: str | None = "full_band"
        self._last_synced: bool = False
        self._osc_reachable: bool = False
        self._ableton_version: str | None = None
        self._routing_channels_cache: dict[tuple[int, str], list[str]] = {}
        self._cached_track_count: int = -1

    def _serialize_presets(self) -> list[dict[str, Any]]:
        return [
            {
                "id": p["id"],
                "label": p["label"],
                "armed": list(p["armed"]),
                "metronome": p["metronome"],
            }
            for p in SESSION_PRESETS.values()
        ]

    def _snapshot_locked(self) -> dict[str, Any]:
        return {
            "ok": True,
            "synced": self._last_synced,
            "osc_reachable": self._osc_reachable,
            "ableton_version": self._ableton_version,
            "dry_run": self.osc.dry_run,
            "active_preset": self._active_preset,
            "song": copy.deepcopy(self._song),
            "scenes": copy.deepcopy(self._scenes),
            "tracks": copy.deepcopy(self._tracks),
            "presets": self._serialize_presets(),
        }

    def _ensure_shadow_track_count_locked(self, count: int) -> None:
        while len(self._tracks) < count:
            idx = len(self._tracks)
            if idx < len(STUDIO_TRACK_BLUEPRINT):
                self._tracks.append(_blueprint_to_track(STUDIO_TRACK_BLUEPRINT[idx], self.num_scenes))
            else:
                self._tracks.append(_make_extra_track(idx, kind="audio", num_scenes=self.num_scenes))

    def _ensure_track_clips_locked(self, track: dict[str, Any]) -> None:
        clips = track.setdefault("clips", [])
        while len(clips) < self.num_scenes:
            clips.append(
                {
                    "index": len(clips),
                    "has_clip": False,
                    "is_playing": False,
                    "is_triggered": False,
                    "is_recording": False,
                    "name": "",
                    "color": None,
                }
            )
        if len(clips) > self.num_scenes:
            del clips[self.num_scenes :]

    def _query_song_scalar(self, address: str, timeout: float = 0.4) -> tuple[bool, Any]:
        res = self.osc.query(address, timeout=timeout)
        if not res.get("ok"):
            return False, None
        reply = res.get("reply") or []
        if not reply:
            return False, None
        return True, reply[0]

    def _build_live_track_stub(
        self,
        idx: int,
        name_str: str,
        kind: str,
        prev_track: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build a true 1:1 track dict — never mislabel non-blueprint tracks as Model 12 channels."""
        fam = infer_track_family(name_str)
        if fam is not None:
            color_int = fam["color_int"]
            track: dict[str, Any] = {
                "index": idx,
                "role_id": fam["role_id"],
                "base_name": fam["base_name"],
                "layer": fam["layer"],
                "name": name_str,
                "short": fam["short"],
                "subtitle": fam["subtitle"],
                "kind": kind,
                "can_be_armed": kind != "group",
                "has_audio_output": kind != "midi",
                "ext_in": fam["ext_in"],
                "input_routing_type": "All Ins" if kind == "midi" else ("Ext. In" if kind == "audio" else ""),
                "input_routing_channel": fam["ext_in"],
                "available_input_routing_channels": [],
                "color": fam["color"],
                "color_int": color_int,
                "arm": False,
                "mute": False,
                "solo": False,
                "volume": UNITY_VOLUME,
                "volume_db": 0.0,
                "panning": 0.0,
                "meter_left": 0.0,
                "meter_right": 0.0,
                "monitoring_state": MONITOR_AUTO if kind == "midi" else MONITOR_OFF,
                "sub_role": fam["sub_role"],
                "aux1_role": fam["aux1_role"],
                "clips": _build_default_clips(self.num_scenes),
            }
        else:
            is_group = kind == "group"
            is_midi = kind == "midi"
            color_int = _EXTRA_TRACK_PALETTE[idx % len(_EXTRA_TRACK_PALETTE)]
            track = {
                "index": idx,
                "role_id": None,
                "base_name": name_str,
                "layer": 1,
                "name": name_str,
                "short": "GRP" if is_group else ("MIDI" if is_midi else f"TRK {idx + 1}"),
                "subtitle": "GROUP" if is_group else ("MIDI" if is_midi else "AUDIO"),
                "kind": kind,
                "can_be_armed": not is_group,
                "has_audio_output": not is_midi,
                "ext_in": "All Ins" if is_midi else ("" if is_group else "Ext. In"),
                "input_routing_type": "All Ins" if is_midi else ("" if is_group else "Ext. In"),
                "input_routing_channel": "",
                "available_input_routing_channels": [],
                "color": _int_to_hex_color(color_int),
                "color_int": color_int,
                "arm": False,
                "mute": False,
                "solo": False,
                "volume": UNITY_VOLUME,
                "volume_db": 0.0,
                "panning": 0.0,
                "meter_left": 0.0,
                "meter_right": 0.0,
                "monitoring_state": MONITOR_AUTO if is_midi else MONITOR_OFF,
                "sub_role": "na",
                "aux1_role": "na",
                "clips": _build_default_clips(self.num_scenes),
            }
        if prev_track and prev_track.get("index") == idx and prev_track.get("kind") == kind:
            track["volume"] = prev_track.get("volume", UNITY_VOLUME)
            track["volume_db"] = prev_track.get("volume_db", 0.0)
            track["panning"] = prev_track.get("panning", 0.0)
            track["monitoring_state"] = prev_track.get("monitoring_state", track["monitoring_state"])
            track["input_routing_type"] = prev_track.get("input_routing_type", track["input_routing_type"])
            track["input_routing_channel"] = prev_track.get("input_routing_channel", track["input_routing_channel"])
            cached = self._routing_channels_cache.get((idx, kind))
            if cached:
                track["available_input_routing_channels"] = list(cached)
        return track

    def _refresh_live_locked(self) -> None:
        prev_by_idx = {t["index"]: t for t in self._tracks}

        # Burst 1: song transport, signature, track count, and real scene names.
        burst1_queries: list[tuple[str, list[Any]]] = [
            ("/live/song/get/tempo", []),
            ("/live/song/get/is_playing", []),
            ("/live/song/get/record_mode", []),
            ("/live/song/get/session_record", []),
            ("/live/song/get/metronome", []),
            ("/live/song/get/loop", []),
            ("/live/song/get/signature_numerator", []),
            ("/live/song/get/signature_denominator", []),
            ("/live/song/get/current_song_time", []),
            ("/live/song/get/num_tracks", []),
            ("/live/song/get/num_scenes", []),
            ("/live/song/get/scenes/name", []),
        ]
        b1 = self.osc.query_batch(burst1_queries, timeout=0.5)
        b1_map = {r["address"]: r for r in b1 if r.get("ok") and r.get("reply")}

        if "/live/song/get/tempo" in b1_map:
            try:
                self._song["tempo"] = round(float(b1_map["/live/song/get/tempo"]["reply"][0]), 2)
            except (TypeError, ValueError):
                pass
        for key, addr in (
            ("is_playing", "/live/song/get/is_playing"),
            ("record_mode", "/live/song/get/record_mode"),
            ("session_record", "/live/song/get/session_record"),
            ("metronome", "/live/song/get/metronome"),
            ("loop", "/live/song/get/loop"),
        ):
            if addr in b1_map:
                self._song[key] = _to_bool(b1_map[addr]["reply"][0])
        if "/live/song/get/signature_numerator" in b1_map and "/live/song/get/signature_denominator" in b1_map:
            try:
                sig_n = int(b1_map["/live/song/get/signature_numerator"]["reply"][0])
                sig_d = int(b1_map["/live/song/get/signature_denominator"]["reply"][0])
                if sig_n > 0 and sig_d > 0:
                    self._song["time_signature"] = f"{sig_n}/{sig_d}"
            except (TypeError, ValueError):
                pass
        if "/live/song/get/current_song_time" in b1_map:
            try:
                self._song["current_song_time"] = round(float(b1_map["/live/song/get/current_song_time"]["reply"][0]), 3)
            except (TypeError, ValueError):
                pass

        if "/live/song/get/num_tracks" not in b1_map:
            return
        try:
            num_tracks = max(0, min(64, int(b1_map["/live/song/get/num_tracks"]["reply"][0])))
        except (TypeError, ValueError):
            return

        total_scenes = self.num_scenes
        if "/live/song/get/num_scenes" in b1_map:
            try:
                total_scenes = max(0, int(b1_map["/live/song/get/num_scenes"]["reply"][0]))
            except (TypeError, ValueError):
                total_scenes = self.num_scenes
        visible_scenes = min(MAX_VISIBLE_SCENES, max(1, total_scenes)) if total_scenes > 0 else self.num_scenes
        scene_names_reply = b1_map.get("/live/song/get/scenes/name", {}).get("reply") or []
        new_scenes: list[dict[str, Any]] = []
        for s_idx in range(visible_scenes):
            raw_s_name = str(scene_names_reply[s_idx]).strip() if s_idx < len(scene_names_reply) and scene_names_reply[s_idx] is not None else ""
            new_scenes.append({"index": s_idx, "name": raw_s_name or f"Scene {s_idx + 1}"})
        self._scenes = new_scenes
        self.num_scenes = len(new_scenes)

        if num_tracks == 0:
            self._tracks = []
            self._routing_channels_cache.clear()
            self._cached_track_count = 0
            return

        if num_tracks != self._cached_track_count:
            self._routing_channels_cache.clear()
            self._cached_track_count = num_tracks

        # Burst 2: safe `/live/song/get/track_data` (no track.volume / track.arm / output meters!).
        bulk = self.osc.query(
            "/live/song/get/track_data",
            [0, num_tracks, *SAFE_TRACK_DATA_PROPS],
            timeout=0.55,
        )
        new_tracks: list[dict[str, Any]] = []
        expected_stride = 11 + 3 * max(0, total_scenes)
        if bulk.get("ok") and isinstance(bulk.get("reply"), list) and expected_stride > 0 and len(bulk["reply"]) == num_tracks * expected_stride:
            flat = bulk["reply"]
            for idx in range(num_tracks):
                base = idx * expected_stride
                (
                    name_val,
                    mute_val,
                    solo_val,
                    color_val,
                    can_arm_val,
                    has_aud_in_val,
                    has_aud_out_val,
                    has_midi_in_val,
                    is_fold_val,
                    playing_slot_raw,
                    fired_slot_raw,
                ) = flat[base : base + 11]

                is_foldable = _to_bool(is_fold_val)
                has_aud_in = _to_bool(has_aud_in_val)
                has_aud_out = _to_bool(has_aud_out_val)
                has_midi_in = _to_bool(has_midi_in_val)
                can_be_armed = _to_bool(can_arm_val) and not is_foldable
                kind = "group" if is_foldable else ("midi" if (has_midi_in and not has_aud_in) else "audio")
                name_str = str(name_val)

                track = self._build_live_track_stub(idx, name_str, kind, prev_by_idx.get(idx))
                track["mute"] = _to_bool(mute_val)
                track["solo"] = _to_bool(solo_val)
                track["can_be_armed"] = can_be_armed
                track["has_audio_output"] = has_aud_out
                track["color"] = _int_to_hex_color(color_val, track["color"])
                if isinstance(color_val, int):
                    track["color_int"] = color_val & 0xFFFFFF

                try:
                    playing_slot_idx = int(playing_slot_raw)
                except (TypeError, ValueError):
                    playing_slot_idx = -1
                try:
                    fired_slot_idx = int(fired_slot_raw)
                except (TypeError, ValueError):
                    fired_slot_idx = -1

                clip_names = flat[base + 11 : base + 11 + total_scenes]
                clip_recs = flat[base + 11 + total_scenes : base + 11 + 2 * total_scenes]
                clip_colors = flat[base + 11 + 2 * total_scenes : base + 11 + 3 * total_scenes]
                self._ensure_track_clips_locked(track)
                for s_idx in range(self.num_scenes):
                    slot = track["clips"][s_idx]
                    c_name = clip_names[s_idx] if s_idx < len(clip_names) else None
                    c_rec = clip_recs[s_idx] if s_idx < len(clip_recs) else False
                    c_col = clip_colors[s_idx] if s_idx < len(clip_colors) else None
                    has_clip = c_name is not None
                    is_rec = _to_bool(c_rec)
                    slot["has_clip"] = has_clip
                    slot["is_recording"] = is_rec
                    slot["is_playing"] = (playing_slot_idx == s_idx) and not is_rec
                    slot["is_triggered"] = fired_slot_idx == s_idx
                    slot["name"] = (str(c_name) if c_name else f"Clip {s_idx + 1}") if has_clip else ""
                    slot["color"] = _int_to_hex_color(c_col, "") if (has_clip and c_col is not None) else None
                new_tracks.append(track)
        else:
            # Per-track pipelined fallback if `track_data` failed or returned unexpected length.
            fb_queries: list[tuple[str, list[Any]]] = []
            for idx in range(num_tracks):
                for addr in (
                    "/live/track/get/name",
                    "/live/track/get/mute",
                    "/live/track/get/solo",
                    "/live/track/get/color",
                    "/live/track/get/can_be_armed",
                    "/live/track/get/has_audio_input",
                    "/live/track/get/has_audio_output",
                    "/live/track/get/has_midi_input",
                    "/live/track/get/is_foldable",
                ):
                    fb_queries.append((addr, [idx]))
            fb_results = self.osc.query_batch(fb_queries, timeout=0.55)
            fb_map: dict[tuple[str, int], list[Any]] = {}
            for r in fb_results:
                if r.get("ok") and r.get("args"):
                    t_i = int(r["args"][0])
                    fb_map[(r["address"], t_i)] = _strip_track_prefix(r["reply"], t_i)
            for idx in range(num_tracks):
                name_str = str((fb_map.get(("/live/track/get/name", idx)) or [f"Track {idx + 1}"])[0])
                is_foldable = _to_bool((fb_map.get(("/live/track/get/is_foldable", idx)) or [0])[0])
                has_aud_in = _to_bool((fb_map.get(("/live/track/get/has_audio_input", idx)) or [1])[0])
                has_aud_out = _to_bool((fb_map.get(("/live/track/get/has_audio_output", idx)) or [1])[0])
                has_midi_in = _to_bool((fb_map.get(("/live/track/get/has_midi_input", idx)) or [0])[0])
                kind = "group" if is_foldable else ("midi" if (has_midi_in and not has_aud_in) else "audio")
                track = self._build_live_track_stub(idx, name_str, kind, prev_by_idx.get(idx))
                track["mute"] = _to_bool((fb_map.get(("/live/track/get/mute", idx)) or [0])[0])
                track["solo"] = _to_bool((fb_map.get(("/live/track/get/solo", idx)) or [0])[0])
                track["can_be_armed"] = _to_bool((fb_map.get(("/live/track/get/can_be_armed", idx)) or [not is_foldable])[0]) and not is_foldable
                track["has_audio_output"] = has_aud_out
                c_vals = fb_map.get(("/live/track/get/color", idx))
                if c_vals:
                    track["color"] = _int_to_hex_color(c_vals[0], track["color"])
                    if isinstance(c_vals[0], int):
                        track["color_int"] = c_vals[0] & 0xFFFFFF
                self._ensure_track_clips_locked(track)
                new_tracks.append(track)

        # Burst 3: mixer (volume, panning), safe arm, monitoring/routing, and safe audio meters.
        b3_queries: list[tuple[str, list[Any]]] = []
        for track in new_tracks:
            idx = track["index"]
            kind = track["kind"]
            b3_queries.append(("/live/track/get/volume", [idx]))
            b3_queries.append(("/live/track/get/panning", [idx]))
            if track.get("can_be_armed"):
                b3_queries.append(("/live/track/get/arm", [idx]))
            if kind != "group":
                b3_queries.append(("/live/track/get/current_monitoring_state", [idx]))
                b3_queries.append(("/live/track/get/input_routing_type", [idx]))
                b3_queries.append(("/live/track/get/input_routing_channel", [idx]))
                if (idx, kind) not in self._routing_channels_cache:
                    b3_queries.append(("/live/track/get/available_input_routing_channels", [idx]))
            if track.get("has_audio_output"):
                b3_queries.append(("/live/track/get/output_meter_left", [idx]))
                b3_queries.append(("/live/track/get/output_meter_right", [idx]))

        b3_results = self.osc.query_batch(b3_queries, timeout=0.55)
        for r in b3_results:
            if not r.get("ok") or not r.get("args"):
                continue
            addr = r["address"]
            t_idx = int(r["args"][0])
            if t_idx < 0 or t_idx >= len(new_tracks):
                continue
            track = new_tracks[t_idx]
            vals = _strip_track_prefix(r["reply"], t_idx)
            if not vals:
                continue
            if addr == "/live/track/get/volume":
                try:
                    vol = max(0.0, min(1.0, float(vals[0])))
                    track["volume"] = round(vol, 4)
                    track["volume_db"] = volume_to_db(vol)
                except (TypeError, ValueError):
                    pass
            elif addr == "/live/track/get/panning":
                try:
                    track["panning"] = round(max(-1.0, min(1.0, float(vals[0]))), 3)
                except (TypeError, ValueError):
                    pass
            elif addr == "/live/track/get/arm":
                track["arm"] = _to_bool(vals[0])
            elif addr == "/live/track/get/current_monitoring_state":
                try:
                    mon = int(vals[0])
                    if mon in (MONITOR_IN, MONITOR_AUTO, MONITOR_OFF):
                        track["monitoring_state"] = mon
                except (TypeError, ValueError):
                    pass
            elif addr == "/live/track/get/input_routing_type":
                track["input_routing_type"] = str(vals[0])
            elif addr == "/live/track/get/input_routing_channel":
                if vals[0]:
                    track["input_routing_channel"] = str(vals[0])
            elif addr == "/live/track/get/available_input_routing_channels":
                ch_list = [str(x) for x in vals if x is not None and str(x).strip()]
                self._routing_channels_cache[(t_idx, track["kind"])] = ch_list
                track["available_input_routing_channels"] = list(ch_list)
            elif addr == "/live/track/get/output_meter_left":
                try:
                    track["meter_left"] = round(max(0.0, min(1.0, float(vals[0]))), 4)
                except (TypeError, ValueError):
                    pass
            elif addr == "/live/track/get/output_meter_right":
                try:
                    track["meter_right"] = round(max(0.0, min(1.0, float(vals[0]))), 4)
                except (TypeError, ValueError):
                    pass

        for track in new_tracks:
            cached = self._routing_channels_cache.get((track["index"], track["kind"]))
            if cached and not track.get("available_input_routing_channels"):
                track["available_input_routing_channels"] = list(cached)
            if not track.get("can_be_armed"):
                track["arm"] = False
            if not track.get("has_audio_output"):
                track["meter_left"] = 0.0
                track["meter_right"] = 0.0

        self._tracks = new_tracks

    def get_state(self, refresh_live: bool = True) -> dict[str, Any]:
        with self._lock:
            if refresh_live:
                ping = self.osc.ping(timeout=0.4)
                self._osc_reachable = bool(ping.get("reachable"))
                self._ableton_version = ping.get("version")
                if self._osc_reachable:
                    self._refresh_live_locked()
                    self._last_synced = True
                else:
                    self._last_synced = False
            return self._snapshot_locked()

    def _try_route_audio_input_locked(
        self,
        track_idx: int,
        ext_in_prefix: str,
        osc_results: list[dict[str, Any]],
    ) -> None:
        r_types = self.osc.query("/live/track/get/available_input_routing_types", [track_idx], timeout=0.15)
        if r_types.get("ok"):
            types = [str(x) for x in _strip_track_prefix(r_types["reply"], track_idx)]
            if "Ext. In" in types:
                osc_results.append(self.osc.send("/live/track/set/input_routing_type", [track_idx, "Ext. In"]))

        r_chans = self.osc.query("/live/track/get/available_input_routing_channels", [track_idx], timeout=0.15)
        if r_chans.get("ok"):
            chans = [str(x) for x in _strip_track_prefix(r_chans["reply"], track_idx)]
            match = None
            for cand in chans:
                stripped = cand.strip()
                if stripped == ext_in_prefix or stripped.startswith(f"{ext_in_prefix} ") or stripped.startswith(f"{ext_in_prefix}/" if "/" not in ext_in_prefix else ext_in_prefix):
                    # Avoid matching "1" to "10" or "11/12".
                    if stripped == ext_in_prefix or stripped.startswith(f"{ext_in_prefix} "):
                        match = cand
                        break
            if match is None:
                for cand in chans:
                    if cand.strip().startswith(ext_in_prefix):
                        if len(ext_in_prefix) == 1 and len(cand.strip()) > 1 and cand.strip()[1].isdigit():
                            continue
                        match = cand
                        break
            if match is not None:
                osc_results.append(self.osc.send("/live/track/set/input_routing_channel", [track_idx, match]))

    def _next_duplicate_name_locked(
        self,
        base_name: str,
        layer_label: str | None = None,
    ) -> tuple[str, int]:
        stem = str(base_name or "Track").strip()
        existing_names = {str(t.get("name") or "").lower() for t in self._tracks}
        family_count = sum(
            1
            for t in self._tracks
            if str(t.get("base_name") or t.get("name") or "").lower() == stem.lower()
        )
        clean_label = str(layer_label or "").strip()
        if clean_label:
            prefix = f"{stem}{_LAYER_SEP}"
            if clean_label.lower().startswith(prefix.lower()):
                clean_label = clean_label[len(prefix) :].strip()
            candidate = f"{stem}{_LAYER_SEP}{clean_label}"
            if candidate.lower() not in existing_names:
                return candidate, max(2, family_count + 1)
            suffix_n = 2
            while f"{candidate} {suffix_n}".lower() in existing_names:
                suffix_n += 1
            return f"{candidate} {suffix_n}", max(2, family_count + 1)

        n = max(2, family_count + 1)
        while f"{stem}{_LAYER_SEP}{n}".lower() in existing_names:
            n += 1
        return f"{stem}{_LAYER_SEP}{n}", n

    def _reindex_tracks_locked(self) -> None:
        for i, track in enumerate(self._tracks):
            track["index"] = i

    def resolve_blueprint_indices(self, bp_idx: int, layer: int | None = None) -> list[int]:
        """Translate a blueprint track index (0..8) into current live track indices."""
        if bp_idx < 0 or bp_idx >= len(STUDIO_TRACK_BLUEPRINT):
            return [bp_idx]
        role_id = STUDIO_TRACK_BLUEPRINT[bp_idx]["role_id"]
        with self._lock:
            matches = [t for t in self._tracks if t.get("role_id") == role_id]
            if not matches:
                return [bp_idx] if bp_idx < len(self._tracks) else []
            if layer is not None:
                layered = [t for t in matches if int(t.get("layer") or 1) == layer]
                return [t["index"] for t in layered] if layered else [matches[0]["index"]]
            return [t["index"] for t in matches]

    def find_role_track_index(self, role_id: str, default: int = 8) -> int:
        with self._lock:
            for t in self._tracks:
                if t.get("role_id") == role_id:
                    return int(t["index"])
            return default

    def duplicate_track(
        self,
        track_idx: int,
        include_clips: bool = False,
        layer_label: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate a track with consistent `Base Name · N` naming, color, routing, and Monitor safety."""
        osc_results: list[dict[str, Any]] = []
        with self._lock:
            if track_idx < 0 or track_idx >= len(self._tracks):
                raise ValueError(f"track_index {track_idx} out of range (0..{len(self._tracks) - 1}).")

            src = self._tracks[track_idx]
            base_name = str(src.get("base_name") or src["name"]).strip()
            new_name, layer_num = self._next_duplicate_name_locked(base_name, layer_label=layer_label)

            if include_clips:
                insert_idx = track_idx + 1
            else:
                last_sib = track_idx
                for i in range(track_idx + 1, len(self._tracks)):
                    cand_base = str(self._tracks[i].get("base_name") or self._tracks[i]["name"]).strip()
                    if cand_base.lower() == base_name.lower():
                        last_sib = i
                    else:
                        break
                insert_idx = last_sib + 1

            if include_clips:
                osc_results.append(self.osc.send("/live/song/duplicate_track", [track_idx]))
                osc_results.append(self.osc.send("/live/track/set/name", [insert_idx, new_name]))
                osc_results.append(self.osc.send("/live/track/set/color", [insert_idx, src["color_int"]]))
                osc_results.append(self.osc.send("/live/track/set/arm", [insert_idx, 1]))
            else:
                create_addr = (
                    "/live/song/create_midi_track"
                    if src["kind"] == "midi"
                    else "/live/song/create_audio_track"
                )
                osc_results.append(self.osc.send(create_addr, [insert_idx]))
                osc_results.append(self.osc.send("/live/track/set/name", [insert_idx, new_name]))
                osc_results.append(self.osc.send("/live/track/set/color", [insert_idx, src["color_int"]]))
                osc_results.append(
                    self.osc.send("/live/track/set/current_monitoring_state", [insert_idx, src["monitoring_state"]])
                )
                osc_results.append(self.osc.send("/live/track/set/volume", [insert_idx, src["volume"]]))
                osc_results.append(self.osc.send("/live/track/set/mute", [insert_idx, 0]))
                osc_results.append(self.osc.send("/live/track/set/solo", [insert_idx, 0]))
                osc_results.append(self.osc.send("/live/track/set/arm", [insert_idx, 1]))
                if self._osc_reachable and src["kind"] == "audio":
                    routed = False
                    r_type = self.osc.query("/live/track/get/input_routing_type", [track_idx], timeout=0.12)
                    r_ch = self.osc.query("/live/track/get/input_routing_channel", [track_idx], timeout=0.12)
                    if r_type.get("ok"):
                        vals_t = _strip_track_prefix(r_type["reply"], track_idx)
                        if vals_t:
                            osc_results.append(
                                self.osc.send("/live/track/set/input_routing_type", [insert_idx, str(vals_t[0])])
                            )
                            routed = True
                    if r_ch.get("ok"):
                        vals_c = _strip_track_prefix(r_ch["reply"], track_idx)
                        if vals_c:
                            osc_results.append(
                                self.osc.send("/live/track/set/input_routing_channel", [insert_idx, str(vals_c[0])])
                            )
                            routed = True
                    if not routed and src.get("ext_in"):
                        self._try_route_audio_input_locked(insert_idx, str(src["ext_in"]), osc_results)

            new_track = copy.deepcopy(src)
            new_track["name"] = new_name[:48]
            new_track["base_name"] = base_name
            new_track["layer"] = layer_num
            new_track["arm"] = True
            new_track["mute"] = False
            new_track["solo"] = False
            if not include_clips:
                new_track["clips"] = _build_default_clips(self.num_scenes)
            self._tracks.insert(insert_idx, new_track)
            self._reindex_tracks_locked()
            self._active_preset = None

            return {
                "ok": True,
                "action": "duplicate",
                "duplicated_from": track_idx,
                "created_index": insert_idx,
                "created_name": new_track["name"],
                "include_clips": bool(include_clips),
                "osc_results": osc_results,
                "state": self._snapshot_locked(),
            }

    def setup_studio_tracks(self, preset: str = "full_band") -> dict[str, Any]:
        """Non-destructively create/align the 9 Model 12 + MIDI tracks and apply a preset.

        Detects Ableton Live's MIDI-first default Live Set (`1-MIDI`, `2-MIDI`, `3-Audio`, `4-Audio`)
        and inserts real Audio tracks at `0..7` instead of renaming MIDI tracks in-place.
        """
        preset_key = preset if preset in SESSION_PRESETS else "full_band"
        osc_results: list[dict[str, Any]] = []

        with self._lock:
            ping = self.osc.ping(timeout=0.45)
            live = bool(ping.get("reachable"))
            self._osc_reachable = live
            self._ableton_version = ping.get("version")

            if live:
                self._refresh_live_locked()

            present_roles = {t.get("role_id") for t in self._tracks if t.get("role_id")}
            required_roles = {bp["role_id"] for bp in STUDIO_TRACK_BLUEPRINT}
            already_layered = (
                len(self._tracks) > len(STUDIO_TRACK_BLUEPRINT)
                and required_roles.issubset(present_roles)
            )

            if already_layered:
                # Preserve duplicated layers and align colors/monitoring/routing by role_id.
                for track in self._tracks:
                    role_id = track.get("role_id")
                    bp = _BP_BY_ROLE.get(role_id) if role_id else None
                    idx = track["index"]
                    if bp:
                        osc_results.append(self.osc.send("/live/track/set/color", [idx, bp["color_int"]]))
                        osc_results.append(
                            self.osc.send("/live/track/set/current_monitoring_state", [idx, bp["default_monitor"]])
                        )
                        track["monitoring_state"] = int(bp["default_monitor"])
                        if live and bp["kind"] == "audio":
                            self._try_route_audio_input_locked(idx, bp["ext_in"], osc_results)
                p_res = self._apply_preset_locked(preset_key, osc_results)
                if live:
                    time.sleep(0.12)
                    self._routing_channels_cache.clear()
                    self._refresh_live_locked()
                return {
                    "ok": True,
                    "preset": preset_key,
                    "live": live,
                    "preserved_layers": True,
                    "osc_results": p_res,
                    "state": self._snapshot_locked(),
                }

            target_total = len(STUDIO_TRACK_BLUEPRINT)
            created_any = False
            if live:
                cur_kinds = [str(t.get("kind") or "audio") for t in self._tracks]
                for bp in STUDIO_TRACK_BLUEPRINT:
                    idx = bp["index"]
                    desired_kind = bp["kind"]
                    addr = (
                        "/live/song/create_midi_track"
                        if desired_kind == "midi"
                        else "/live/song/create_audio_track"
                    )
                    if idx >= len(cur_kinds):
                        osc_results.append(self.osc.send(addr, [-1]))
                        cur_kinds.append(desired_kind)
                        created_any = True
                    elif cur_kinds[idx] != desired_kind:
                        # Never rename Ableton's default 1-MIDI / 2-MIDI into Audio tracks!
                        osc_results.append(self.osc.send(addr, [idx]))
                        cur_kinds.insert(idx, desired_kind)
                        created_any = True
                if created_any:
                    time.sleep(0.14)
            else:
                existing_count = len(self._tracks)
                for idx in range(existing_count, target_total):
                    bp = STUDIO_TRACK_BLUEPRINT[idx]
                    addr = (
                        "/live/song/create_midi_track"
                        if bp["kind"] == "midi"
                        else "/live/song/create_audio_track"
                    )
                    osc_results.append(self.osc.send(addr, [-1]))

            # Align track properties, safety monitoring state, and routing.
            for bp in STUDIO_TRACK_BLUEPRINT:
                idx = bp["index"]
                osc_results.append(self.osc.send("/live/track/set/name", [idx, bp["name"]]))
                osc_results.append(self.osc.send("/live/track/set/color", [idx, bp["color_int"]]))
                osc_results.append(
                    self.osc.send("/live/track/set/current_monitoring_state", [idx, bp["default_monitor"]])
                )
                osc_results.append(self.osc.send("/live/track/set/volume", [idx, UNITY_VOLUME]))
                osc_results.append(self.osc.send("/live/track/set/mute", [idx, 0]))
                osc_results.append(self.osc.send("/live/track/set/solo", [idx, 0]))
                if live and bp["kind"] == "audio":
                    self._try_route_audio_input_locked(idx, bp["ext_in"], osc_results)

            # Reset shadow blueprint tracks (preserve any extra tracks beyond index 8).
            extras = [copy.deepcopy(t) for t in self._tracks[target_total:]]
            self._tracks = [_blueprint_to_track(bp, self.num_scenes) for bp in STUDIO_TRACK_BLUEPRINT] + extras
            self._reindex_tracks_locked()

            # Apply requested preset arming & metronome.
            p_res = self._apply_preset_locked(preset_key, osc_results)
            if live:
                time.sleep(0.12)
                self._routing_channels_cache.clear()
                self._refresh_live_locked()
            return {
                "ok": True,
                "preset": preset_key,
                "live": live,
                "osc_results": p_res,
                "state": self._snapshot_locked(),
            }

    def start_new_session(
        self,
        preset: str = "full_band",
        tempo: float | None = None,
        force_clear: bool = False,
    ) -> dict[str, Any]:
        """Reset Ableton Live (or shadow state) to a brand-new 9-track Model 12 session + 4 scenes."""
        preset_key = preset if preset in SESSION_PRESETS else "full_band"
        osc_results: list[dict[str, Any]] = []

        with self._lock:
            ping = self.osc.ping(timeout=0.45)
            live = bool(ping.get("reachable"))
            self._osc_reachable = live
            self._ableton_version = ping.get("version")

            if live:
                self._refresh_live_locked()
                clip_count = sum(
                    1
                    for t in self._tracks
                    for c in (t.get("clips") or [])
                    if c.get("has_clip")
                )
                if clip_count > 0 and not force_clear:
                    return {
                        "ok": False,
                        "needs_confirm": True,
                        "clip_count": clip_count,
                        "live": True,
                        "error": (
                            f"Current Ableton Live Set contains {clip_count} clip(s). "
                            "Confirm to clear and start a fresh 9-track Model 12 session "
                            "(Undoable with Cmd+Z in Ableton)."
                        ),
                        "state": self._snapshot_locked(),
                    }

                # Stop playback & recording cleanly before rebuilding.
                osc_results.append(self.osc.send("/live/song/stop_playing", []))
                osc_results.append(self.osc.send("/live/song/stop_all_clips", []))
                osc_results.append(self.osc.send("/live/song/set/record_mode", [0]))
                osc_results.append(self.osc.send("/live/song/set/session_record", [0]))

                ok_num, num_raw = self._query_song_scalar("/live/song/get/num_tracks", timeout=0.4)
                old_num = int(num_raw) if ok_num else len(self._tracks)

                # Create 1 fresh audio track at the end so deleting old tracks never leaves 0 tracks.
                osc_results.append(self.osc.send("/live/song/create_audio_track", [-1]))
                for idx in range(old_num - 1, -1, -1):
                    osc_results.append(self.osc.send("/live/song/delete_track", [idx]))

                # Build the remaining 7 audio tracks + 1 MIDI Drum Rack track (total = 9).
                for bp in STUDIO_TRACK_BLUEPRINT[1:]:
                    addr = (
                        "/live/song/create_midi_track"
                        if bp["kind"] == "midi"
                        else "/live/song/create_audio_track"
                    )
                    osc_results.append(self.osc.send(addr, [-1]))

                # Align scenes to the 4 default Studio Rig scenes.
                target_scenes = len(DEFAULT_SCENE_NAMES)
                ok_sc, sc_raw = self._query_song_scalar("/live/song/get/num_scenes", timeout=0.4)
                old_scenes = int(sc_raw) if ok_sc else len(self._scenes)
                if old_scenes < target_scenes:
                    for _ in range(old_scenes, target_scenes):
                        osc_results.append(self.osc.send("/live/song/create_scene", [-1]))
                elif old_scenes > target_scenes:
                    for s_idx in range(old_scenes - 1, target_scenes - 1, -1):
                        osc_results.append(self.osc.send("/live/song/delete_scene", [s_idx]))
                time.sleep(0.16)

                for s_idx, s_name in enumerate(DEFAULT_SCENE_NAMES):
                    osc_results.append(self.osc.send("/live/scene/set/name", [s_idx, s_name]))

                for bp in STUDIO_TRACK_BLUEPRINT:
                    idx = bp["index"]
                    osc_results.append(self.osc.send("/live/track/set/name", [idx, bp["name"]]))
                    osc_results.append(self.osc.send("/live/track/set/color", [idx, bp["color_int"]]))
                    osc_results.append(
                        self.osc.send("/live/track/set/current_monitoring_state", [idx, bp["default_monitor"]])
                    )
                    osc_results.append(self.osc.send("/live/track/set/volume", [idx, UNITY_VOLUME]))
                    osc_results.append(self.osc.send("/live/track/set/panning", [idx, 0.0]))
                    osc_results.append(self.osc.send("/live/track/set/mute", [idx, 0]))
                    osc_results.append(self.osc.send("/live/track/set/solo", [idx, 0]))
                    if bp["kind"] == "audio":
                        self._try_route_audio_input_locked(idx, bp["ext_in"], osc_results)

                if tempo is not None:
                    bpm = max(40.0, min(260.0, round(float(tempo), 2)))
                    self._song["tempo"] = bpm
                    osc_results.append(self.osc.send("/live/song/set/tempo", [bpm]))

                self.num_scenes = target_scenes
                self._scenes = [{"index": i, "name": DEFAULT_SCENE_NAMES[i]} for i in range(target_scenes)]
                self._tracks = [_blueprint_to_track(bp, target_scenes) for bp in STUDIO_TRACK_BLUEPRINT]
                self._reindex_tracks_locked()
                p_res = self._apply_preset_locked(preset_key, osc_results)
                time.sleep(0.14)
                self._routing_channels_cache.clear()
                self._refresh_live_locked()
                return {
                    "ok": True,
                    "live": True,
                    "preset": preset_key,
                    "osc_results": p_res,
                    "state": self._snapshot_locked(),
                }

            # Offline shadow reset.
            self._song["is_playing"] = False
            self._song["record_mode"] = False
            self._song["session_record"] = False
            self._song["current_song_time"] = 0.0
            if tempo is not None:
                self._song["tempo"] = max(40.0, min(260.0, round(float(tempo), 2)))
            target_scenes = len(DEFAULT_SCENE_NAMES)
            self.num_scenes = target_scenes
            self._scenes = [{"index": i, "name": DEFAULT_SCENE_NAMES[i]} for i in range(target_scenes)]
            self._tracks = [_blueprint_to_track(bp, target_scenes) for bp in STUDIO_TRACK_BLUEPRINT]
            self._reindex_tracks_locked()
            p_res = self._apply_preset_locked(preset_key, osc_results)
            return {
                "ok": True,
                "live": False,
                "preset": preset_key,
                "osc_results": p_res,
                "state": self._snapshot_locked(),
            }

    def _apply_preset_locked(
        self,
        preset_id: str,
        osc_results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if preset_id not in SESSION_PRESETS:
            raise ValueError(f"Unknown preset: {preset_id!r}")
        spec = SESSION_PRESETS[preset_id]
        role_set = set(spec.get("roles") or ())
        armed_set = set(spec["armed"])
        for track in self._tracks:
            role_id = track.get("role_id")
            should_arm = (role_id in role_set) if role_id else (track["index"] in armed_set)
            track["arm"] = should_arm
            osc_results.append(self.osc.send("/live/track/set/arm", [track["index"], 1 if should_arm else 0]))
        if spec["metronome"] is not None:
            metro_on = bool(spec["metronome"])
            self._song["metronome"] = metro_on
            osc_results.append(self.osc.send("/live/song/set/metronome", [1 if metro_on else 0]))
        self._active_preset = preset_id
        return osc_results

    def apply_preset(self, preset_id: str) -> dict[str, Any]:
        with self._lock:
            osc_results = self._apply_preset_locked(preset_id, [])
            return {
                "ok": True,
                "preset": preset_id,
                "osc_results": osc_results,
                "state": self._snapshot_locked(),
            }

    def update_track(self, body: dict[str, Any]) -> dict[str, Any]:
        action = str(body.get("action") or "set").strip().lower()
        osc_results: list[dict[str, Any]] = []

        with self._lock:
            if action in ("create_audio", "create_midi"):
                kind = "midi" if action == "create_midi" else "audio"
                addr = "/live/song/create_midi_track" if kind == "midi" else "/live/song/create_audio_track"
                osc_results.append(self.osc.send(addr, [-1]))
                new_idx = len(self._tracks)
                custom_name = str(body.get("name") or "").strip() or None
                arm_val = _to_bool(body.get("arm", False))
                new_track = _make_extra_track(
                    new_idx,
                    kind=kind,
                    name=custom_name,
                    arm=arm_val,
                    num_scenes=self.num_scenes,
                )
                self._tracks.append(new_track)
                osc_results.append(self.osc.send("/live/track/set/name", [new_idx, new_track["name"]]))
                osc_results.append(
                    self.osc.send("/live/track/set/current_monitoring_state", [new_idx, new_track["monitoring_state"]])
                )
                if arm_val:
                    osc_results.append(self.osc.send("/live/track/set/arm", [new_idx, 1]))
                if self._osc_reachable:
                    time.sleep(0.12)
                    self._routing_channels_cache.clear()
                    self._refresh_live_locked()
                return {"ok": True, "action": action, "osc_results": osc_results, "state": self._snapshot_locked()}

            raw_idx = body.get("track_index")
            try:
                track_idx = int(raw_idx)
            except (TypeError, ValueError) as exc:
                raise ValueError("track_index must be an integer.") from exc
            if track_idx < 0 or track_idx >= len(self._tracks):
                raise ValueError(f"track_index {track_idx} out of range (0..{len(self._tracks) - 1}).")

            track = self._tracks[track_idx]

            if action == "duplicate":
                dup_res = self.duplicate_track(
                    track_idx,
                    include_clips=_to_bool(body.get("include_clips", False)),
                    layer_label=str(body.get("layer_label") or "").strip() or None,
                )
                if self._osc_reachable:
                    time.sleep(0.12)
                    self._routing_channels_cache.clear()
                    self._refresh_live_locked()
                    dup_res["state"] = self._snapshot_locked()
                return dup_res

            if action == "delete":
                if len(self._tracks) <= 1:
                    raise ValueError("Cannot delete the last remaining track.")
                osc_results.append(self.osc.send("/live/song/delete_track", [track_idx]))
                del self._tracks[track_idx]
                self._reindex_tracks_locked()
                self._active_preset = None
                if self._osc_reachable:
                    time.sleep(0.12)
                    self._routing_channels_cache.clear()
                    self._refresh_live_locked()
                return {"ok": True, "action": action, "deleted_index": track_idx, "osc_results": osc_results, "state": self._snapshot_locked()}

            if action == "stop_clips":
                osc_results.append(self.osc.send("/live/track/stop_all_clips", [track_idx]))
                for slot in track["clips"]:
                    slot["is_playing"] = False
                    slot["is_triggered"] = False
                    slot["is_recording"] = False
                return {"ok": True, "action": action, "osc_results": osc_results, "state": self._snapshot_locked()}

            if action != "set":
                raise ValueError(f"Unknown track action: {action!r}")

            if "arm" in body:
                val = _to_bool(body["arm"])
                track["arm"] = val
                self._active_preset = None
                osc_results.append(self.osc.send("/live/track/set/arm", [track_idx, 1 if val else 0]))

            if "mute" in body:
                val = _to_bool(body["mute"])
                track["mute"] = val
                osc_results.append(self.osc.send("/live/track/set/mute", [track_idx, 1 if val else 0]))

            if "solo" in body:
                val = _to_bool(body["solo"])
                track["solo"] = val
                osc_results.append(self.osc.send("/live/track/set/solo", [track_idx, 1 if val else 0]))

            if "volume" in body:
                try:
                    vol = max(0.0, min(1.0, float(body["volume"])))
                except (TypeError, ValueError) as exc:
                    raise ValueError("volume must be a number between 0.0 and 1.0.") from exc
                track["volume"] = round(vol, 4)
                track["volume_db"] = volume_to_db(vol)
                osc_results.append(self.osc.send("/live/track/set/volume", [track_idx, round(vol, 4)]))

            if "panning" in body:
                try:
                    pan = max(-1.0, min(1.0, float(body["panning"])))
                except (TypeError, ValueError) as exc:
                    raise ValueError("panning must be a number between -1.0 and 1.0.") from exc
                track["panning"] = round(pan, 3)
                osc_results.append(self.osc.send("/live/track/set/panning", [track_idx, round(pan, 3)]))

            if "monitoring_state" in body:
                try:
                    mon = int(body["monitoring_state"])
                except (TypeError, ValueError) as exc:
                    raise ValueError("monitoring_state must be 0 (In), 1 (Auto), or 2 (Off).") from exc
                if mon not in (MONITOR_IN, MONITOR_AUTO, MONITOR_OFF):
                    raise ValueError("monitoring_state must be 0 (In), 1 (Auto), or 2 (Off).")
                track["monitoring_state"] = mon
                osc_results.append(self.osc.send("/live/track/set/current_monitoring_state", [track_idx, mon]))

            if "name" in body:
                clean_name = str(body["name"] or "").strip()
                if not clean_name:
                    raise ValueError("Track name must not be empty.")
                keep_prefix = _to_bool(body.get("keep_prefix", False))
                base = str(track.get("base_name") or "").strip()
                if (
                    keep_prefix
                    and base
                    and not clean_name.lower().startswith(base.lower())
                    and not _LEADING_CH_RE.match(clean_name)
                ):
                    clean_name = f"{base}{_LAYER_SEP}{clean_name}"
                track["name"] = clean_name[:48]
                if not keep_prefix:
                    fam = infer_track_family(track["name"], track)
                    if fam:
                        track["role_id"] = fam.get("role_id")
                        track["base_name"] = fam.get("base_name", track["name"])
                        track["layer"] = fam.get("layer", 1)
                    else:
                        track["base_name"] = track["name"]
                        track["layer"] = 1
                osc_results.append(self.osc.send("/live/track/set/name", [track_idx, track["name"]]))

            if "input_routing_type" in body:
                rt_str = str(body["input_routing_type"] or "").strip()
                if rt_str:
                    track["input_routing_type"] = rt_str
                    osc_results.append(self.osc.send("/live/track/set/input_routing_type", [track_idx, rt_str]))
                    self._routing_channels_cache.pop((track_idx, track["kind"]), None)

            if "input_routing_channel" in body:
                ch_str = str(body["input_routing_channel"] or "").strip()
                if ch_str:
                    track["input_routing_channel"] = ch_str
                    osc_results.append(self.osc.send("/live/track/set/input_routing_channel", [track_idx, ch_str]))

            return {"ok": True, "action": action, "osc_results": osc_results, "state": self._snapshot_locked()}

    def control_transport(self, body: dict[str, Any]) -> dict[str, Any]:
        action = str(body.get("action") or "").strip().lower()
        osc_results: list[dict[str, Any]] = []

        with self._lock:
            if action == "play":
                self._song["is_playing"] = True
                osc_results.append(self.osc.send("/live/song/start_playing", []))
            elif action == "stop":
                self._song["is_playing"] = False
                self._song["record_mode"] = False
                self._song["session_record"] = False
                for track in self._tracks:
                    for slot in track["clips"]:
                        slot["is_recording"] = False
                        slot["is_playing"] = False
                osc_results.append(self.osc.send("/live/song/stop_playing", []))
            elif action == "arrangement_record":
                val = _to_bool(body["value"]) if "value" in body else (not self._song["record_mode"])
                self._song["record_mode"] = val
                osc_results.append(self.osc.send("/live/song/set/record_mode", [1 if val else 0]))
                if val and not self._song["is_playing"]:
                    self._song["is_playing"] = True
                    osc_results.append(self.osc.send("/live/song/start_playing", []))
            elif action == "session_record":
                if "value" in body:
                    val = _to_bool(body["value"])
                    self._song["session_record"] = val
                    osc_results.append(self.osc.send("/live/song/set/session_record", [1 if val else 0]))
                else:
                    self._song["session_record"] = not self._song["session_record"]
                    osc_results.append(self.osc.send("/live/song/trigger_session_record", []))
                if self._song["session_record"]:
                    self._song["is_playing"] = True
            elif action == "metronome":
                val = _to_bool(body["value"]) if "value" in body else (not self._song["metronome"])
                self._song["metronome"] = val
                osc_results.append(self.osc.send("/live/song/set/metronome", [1 if val else 0]))
            elif action == "loop":
                val = _to_bool(body["value"]) if "value" in body else (not self._song["loop"])
                self._song["loop"] = val
                osc_results.append(self.osc.send("/live/song/set/loop", [1 if val else 0]))
            elif action == "set_tempo":
                try:
                    bpm = float(body.get("bpm"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("bpm must be a number.") from exc
                bpm = max(40.0, min(260.0, round(bpm, 2)))
                self._song["tempo"] = bpm
                osc_results.append(self.osc.send("/live/song/set/tempo", [float(bpm)]))
            elif action == "tap_tempo":
                osc_results.append(self.osc.send("/live/song/tap_tempo", []))
            elif action == "undo":
                osc_results.append(self.osc.send("/live/song/undo", []))
            elif action == "redo":
                osc_results.append(self.osc.send("/live/song/redo", []))
            elif action == "capture_midi":
                osc_results.append(self.osc.send("/live/song/capture_midi", []))
            elif action == "stop_all_clips":
                for track in self._tracks:
                    for slot in track["clips"]:
                        slot["is_playing"] = False
                        slot["is_triggered"] = False
                        slot["is_recording"] = False
                osc_results.append(self.osc.send("/live/song/stop_all_clips", []))
            elif action == "create_scene":
                if len(self._scenes) >= MAX_VISIBLE_SCENES:
                    raise ValueError(f"Maximum {MAX_VISIBLE_SCENES} visible scenes reached.")
                osc_results.append(self.osc.send("/live/song/create_scene", [-1]))
                new_idx = len(self._scenes)
                s_name = str(body.get("name") or f"Scene {new_idx + 1}").strip() or f"Scene {new_idx + 1}"
                self._scenes.append({"index": new_idx, "name": s_name})
                self.num_scenes = len(self._scenes)
                for track in self._tracks:
                    self._ensure_track_clips_locked(track)
                osc_results.append(self.osc.send("/live/scene/set/name", [new_idx, s_name]))
            elif action == "rename_scene":
                try:
                    scene_idx = int(body.get("scene_index"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("scene_index must be an integer.") from exc
                if scene_idx < 0 or scene_idx >= len(self._scenes):
                    raise ValueError(f"scene_index {scene_idx} out of range.")
                clean_name = str(body.get("name") or "").strip()
                if not clean_name:
                    raise ValueError("Scene name must not be empty.")
                self._scenes[scene_idx]["name"] = clean_name[:40]
                osc_results.append(self.osc.send("/live/scene/set/name", [scene_idx, self._scenes[scene_idx]["name"]]))
            elif action == "stop_clip":
                try:
                    track_idx = int(body.get("track_index"))
                    slot_idx = int(body.get("clip_slot"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("track_index and clip_slot must be integers.") from exc
                if track_idx < 0 or track_idx >= len(self._tracks):
                    raise ValueError(f"track_index {track_idx} out of range.")
                if slot_idx < 0 or slot_idx >= self.num_scenes:
                    raise ValueError(f"clip_slot {slot_idx} out of range.")
                osc_results.append(self.osc.send("/live/clip_slot/stop", [track_idx, slot_idx]))
                slot = self._tracks[track_idx]["clips"][slot_idx]
                slot["is_playing"] = False
                slot["is_triggered"] = False
                slot["is_recording"] = False
            elif action == "delete_clip":
                try:
                    track_idx = int(body.get("track_index"))
                    slot_idx = int(body.get("clip_slot"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("track_index and clip_slot must be integers.") from exc
                if track_idx < 0 or track_idx >= len(self._tracks):
                    raise ValueError(f"track_index {track_idx} out of range.")
                if slot_idx < 0 or slot_idx >= self.num_scenes:
                    raise ValueError(f"clip_slot {slot_idx} out of range.")
                osc_results.append(self.osc.send("/live/track/delete_clip", [track_idx, slot_idx]))
                slot = self._tracks[track_idx]["clips"][slot_idx]
                slot["has_clip"] = False
                slot["is_playing"] = False
                slot["is_triggered"] = False
                slot["is_recording"] = False
                slot["name"] = ""
                slot["color"] = None
            elif action == "set_count_in":
                try:
                    bars = int(body.get("bars", 2))
                except (TypeError, ValueError) as exc:
                    raise ValueError("bars must be an integer (0, 1, 2, or 4).") from exc
                if bars not in (0, 1, 2, 4):
                    raise ValueError("count-in bars must be 0, 1, 2, or 4.")
                self._song["count_in"] = bars
            elif action == "fire_scene":
                try:
                    scene_idx = int(body.get("scene_index"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("scene_index must be an integer.") from exc
                if scene_idx < 0 or scene_idx > 15:
                    raise ValueError("scene_index out of range (0..15).")
                osc_results.append(self.osc.send("/live/scene/fire", [scene_idx]))
                self._apply_scene_fire_locked(scene_idx)
            elif action == "fire_clip":
                try:
                    track_idx = int(body.get("track_index"))
                    slot_idx = int(body.get("clip_slot"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("track_index and clip_slot must be integers.") from exc
                if track_idx < 0 or track_idx >= len(self._tracks):
                    raise ValueError(f"track_index {track_idx} out of range.")
                if slot_idx < 0 or slot_idx >= self.num_scenes:
                    raise ValueError(f"clip_slot {slot_idx} out of range (0..{self.num_scenes - 1}).")
                osc_results.append(self.osc.send("/live/clip_slot/fire", [track_idx, slot_idx]))
                self._apply_clip_fire_locked(track_idx, slot_idx)
            elif action == "create_midi_clip":
                try:
                    track_idx = int(body.get("track_index"))
                    slot_idx = int(body.get("clip_slot"))
                    beats = float(body.get("beats", 8.0))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Invalid track_index, clip_slot, or beats.") from exc
                if track_idx < 0 or track_idx >= len(self._tracks):
                    raise ValueError(f"track_index {track_idx} out of range.")
                if slot_idx < 0 or slot_idx >= self.num_scenes:
                    raise ValueError(f"clip_slot {slot_idx} out of range.")
                beats = max(1.0, min(64.0, beats))
                osc_results.append(self.osc.send("/live/clip_slot/create_clip", [track_idx, slot_idx, beats]))
                slot = self._tracks[track_idx]["clips"][slot_idx]
                slot["has_clip"] = True
                slot["name"] = str(body.get("name") or f"MIDI {int(beats // 4)}B")
            else:
                raise ValueError(f"Unknown transport action: {action!r}")

            return {"ok": True, "action": action, "osc_results": osc_results, "state": self._snapshot_locked()}

    def _apply_scene_fire_locked(self, scene_idx: int) -> None:
        self._song["is_playing"] = True
        for track in self._tracks:
            self._ensure_track_clips_locked(track)
            if scene_idx >= len(track["clips"]):
                continue
            for idx, s in enumerate(track["clips"]):
                if idx != scene_idx:
                    s["is_playing"] = False
                    s["is_recording"] = False
            slot = track["clips"][scene_idx]
            if slot["has_clip"]:
                slot["is_playing"] = True
                slot["is_recording"] = False
            elif track["arm"]:
                slot["has_clip"] = True
                slot["is_recording"] = True
                slot["is_playing"] = False
                slot["name"] = f"Take {scene_idx + 1}"

    def _apply_clip_fire_locked(self, track_idx: int, slot_idx: int) -> None:
        if track_idx < 0 or track_idx >= len(self._tracks):
            return
        track = self._tracks[track_idx]
        self._ensure_track_clips_locked(track)
        if slot_idx < 0 or slot_idx >= len(track["clips"]):
            return
        self._song["is_playing"] = True
        for idx, s in enumerate(track["clips"]):
            if idx != slot_idx:
                s["is_playing"] = False
                s["is_recording"] = False
        slot = track["clips"][slot_idx]
        if slot["is_recording"]:
            slot["is_recording"] = False
            slot["is_playing"] = True
        elif slot["has_clip"]:
            slot["is_playing"] = True
            slot["is_recording"] = False
        elif track["arm"]:
            slot["has_clip"] = True
            slot["is_recording"] = True
            slot["is_playing"] = False
            slot["name"] = f"Take {slot_idx + 1}"

    def apply_osc_actions(self, osc_actions: list[dict[str, Any]]) -> None:
        """Mirror OSC mutations from voice commands or drum capture into shadow state."""
        if not osc_actions:
            return
        with self._lock:
            for msg in osc_actions:
                addr = str(msg.get("address") or "")
                args = list(msg.get("args") or [])
                if addr == "/live/song/set/tempo" and args:
                    try:
                        self._song["tempo"] = round(max(40.0, min(260.0, float(args[0]))), 2)
                    except (TypeError, ValueError):
                        pass
                elif addr == "/live/song/set/metronome" and args:
                    self._song["metronome"] = _to_bool(args[0])
                elif addr == "/live/song/set/loop" and args:
                    self._song["loop"] = _to_bool(args[0])
                elif addr == "/live/song/set/record_mode" and args:
                    self._song["record_mode"] = _to_bool(args[0])
                elif addr == "/live/song/set/session_record" and args:
                    self._song["session_record"] = _to_bool(args[0])
                elif addr == "/live/song/trigger_session_record":
                    self._song["session_record"] = not self._song["session_record"]
                    if self._song["session_record"]:
                        self._song["is_playing"] = True
                elif addr == "/live/song/start_playing":
                    self._song["is_playing"] = True
                elif addr == "/live/song/stop_playing":
                    self._song["is_playing"] = False
                    self._song["record_mode"] = False
                    self._song["session_record"] = False
                    for track in self._tracks:
                        for slot in track["clips"]:
                            slot["is_playing"] = False
                            slot["is_recording"] = False
                elif addr == "/live/song/stop_all_clips":
                    for track in self._tracks:
                        for slot in track["clips"]:
                            slot["is_playing"] = False
                            slot["is_recording"] = False
                elif addr == "/live/scene/fire" and args:
                    try:
                        self._apply_scene_fire_locked(int(args[0]))
                    except (TypeError, ValueError):
                        pass
                elif addr == "/live/clip_slot/create_clip" and len(args) >= 2:
                    try:
                        t_idx, s_idx = int(args[0]), int(args[1])
                        self._ensure_shadow_track_count_locked(t_idx + 1)
                        self._ensure_track_clips_locked(self._tracks[t_idx])
                        if 0 <= s_idx < len(self._tracks[t_idx]["clips"]):
                            slot = self._tracks[t_idx]["clips"][s_idx]
                            slot["has_clip"] = True
                            if not slot["name"]:
                                slot["name"] = "Drum Clip" if t_idx == 8 else f"Clip {s_idx + 1}"
                    except (TypeError, ValueError):
                        pass
                elif addr == "/live/clip_slot/fire" and len(args) >= 2:
                    try:
                        self._apply_clip_fire_locked(int(args[0]), int(args[1]))
                    except (TypeError, ValueError):
                        pass
                elif addr in (
                    "/live/track/set/arm",
                    "/live/track/set/mute",
                    "/live/track/set/solo",
                    "/live/track/set/current_monitoring_state",
                ) and len(args) >= 2:
                    try:
                        t_idx = int(args[0])
                        self._ensure_shadow_track_count_locked(t_idx + 1)
                        track = self._tracks[t_idx]
                        if addr.endswith("/arm"):
                            track["arm"] = _to_bool(args[1])
                            self._active_preset = None
                        elif addr.endswith("/mute"):
                            track["mute"] = _to_bool(args[1])
                        elif addr.endswith("/solo"):
                            track["solo"] = _to_bool(args[1])
                        elif addr.endswith("/current_monitoring_state"):
                            mon = int(args[1])
                            if mon in (MONITOR_IN, MONITOR_AUTO, MONITOR_OFF):
                                track["monitoring_state"] = mon
                    except (TypeError, ValueError):
                        pass
