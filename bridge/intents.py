"""Deterministic, non-destructive voice command parser and executor for studio-rig-ai."""

from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from .osc_client import AbletonOSCClient

DEFAULT_WAKE_WORDS: tuple[str, ...] = (
    "studio",
    "hey studio",
    "yo studio",
    "ok studio",
    "computer",
)

# 0-indexed tracks in StudioRig_Template.als matching Adam's TASCAM Model 12 channel map
TRACK_MAP: dict[int, dict[str, Any]] = {
    0: {
        "name": "Ch 1 — Roland Piano (FA-08)",
        "channel": "Ch 1",
        "instrument": True,
        "aliases": ("roland piano", "fa-08", "fa08", "roland", "workstation", "piano", "keys", "ch 1", "ch1", "channel 1", "track 1"),
    },
    1: {
        "name": "Ch 2 — Casio Keyboard (ToneBank)",
        "channel": "Ch 2",
        "instrument": True,
        "aliases": ("casio keyboard", "tonebank", "casio", "keyboard", "ct-650", "ct-660", "ct-655", "ct650", "ct660", "ct655", "ch 2", "ch2", "channel 2", "track 2"),
    },
    2: {
        "name": "Ch 3 — Korg minilogue",
        "channel": "Ch 3",
        "instrument": True,
        "aliases": ("minilogue", "korg", "analog synth", "synth", "ch 3", "ch3", "channel 3", "track 3"),
    },
    3: {
        "name": "Ch 4 — Electric Guitar",
        "channel": "Ch 4",
        "instrument": True,
        "aliases": ("electric guitar", "guitar", "gtr", "ch 4", "ch4", "channel 4", "track 4"),
    },
    4: {
        "name": "Ch 5 — Electric Bass",
        "channel": "Ch 5",
        "instrument": True,
        "aliases": ("electric bass", "bass", "ch 5", "ch5", "channel 5", "track 5"),
    },
    5: {
        "name": "Ch 6 — Mic 1 (Shure SM58)",
        "channel": "Ch 6",
        "instrument": True,
        "aliases": ("mic 1", "mic1", "vocal mic", "sm58", "vocals", "vocal", "voice", "mic", "microphone", "ch 6", "ch6", "channel 6", "track 6"),
    },
    6: {
        "name": "Ch 7 — Mic 2 (Shure SM57 / Amp / Doumbek)",
        "channel": "Ch 7",
        "instrument": True,
        "aliases": ("mic 2", "mic2", "second mic", "amp mic", "sm57", "doumbek", "ch 7/8", "ch 7", "ch7", "channel 7", "track 7"),
    },
    7: {
        "name": "Ch 9/10 — FX Send / Looper Return",
        "channel": "Ch 9/10",
        "instrument": False,
        "aliases": ("fx send", "fx return", "fx bus", "pedal return", "aux 1 return", "global pedals", "pedals", "pedal", "loop return", "rc-500", "rc500", "looper", "fx", "ch 9/10", "ch 9-10", "ch 9", "ch 10", "channel 9", "track 8"),
    },
    8: {
        "name": "MIDI Drum Rack (Beatbox / Doumbek)",
        "channel": "MIDI",
        "instrument": False,
        "aliases": ("drum rack", "midi drums", "drum track", "drums", "track 9"),
    },
}

DEFAULT_INSTRUMENT_TRACKS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)

# BOSS RC-500 MIDI Channel 14 (1-indexed)
RC500_CHANNEL = 14
RC500_CC_MAP: dict[str, dict[str, Any]] = {
    "t1_rec_ply": {"cc": 80, "label": "BOSS RC-500 Track 1 REC/PLY (CC 80)"},
    "t2_rec_ply": {"cc": 81, "label": "BOSS RC-500 Track 2 REC/PLY (CC 81)"},
    "t1_ply_stp": {"cc": 82, "label": "BOSS RC-500 Track 1 PLY/STP (CC 82)"},
    "t2_ply_stp": {"cc": 83, "label": "BOSS RC-500 Track 2 PLY/STP (CC 83)"},
    "undo_redo": {"cc": 84, "label": "BOSS RC-500 UNDO/REDO (CC 84)"},
    "all_start": {"cc": 85, "label": "BOSS RC-500 ALL START (CC 85)"},
    "loop_fx": {"cc": 86, "label": "BOSS RC-500 LOOP FX (CC 86)"},
    "rhythm_ps": {"cc": 87, "label": "BOSS RC-500 RHYTHM PLAY/STOP (CC 87)"},
}

# Korg minilogue MIDI Channel 3 (1-indexed)
MINILOGUE_CHANNEL = 3
MINILOGUE_CC_MAP: dict[str, dict[str, Any]] = {
    "cutoff": {"cc": 43, "label": "Filter Cutoff", "aliases": ("filter cutoff", "cutoff", "filter")},
    "resonance": {"cc": 44, "label": "Filter Resonance", "aliases": ("filter resonance", "resonance", "res")},
    "cutoff_eg_int": {"cc": 45, "label": "Cutoff EG Int", "aliases": ("cutoff eg int", "cutoff eg", "eg int")},
    "amp_attack": {"cc": 16, "label": "Amp Attack", "aliases": ("amp attack", "attack")},
    "amp_decay": {"cc": 17, "label": "Amp Decay", "aliases": ("amp decay", "decay")},
    "amp_sustain": {"cc": 18, "label": "Amp Sustain", "aliases": ("amp sustain", "sustain")},
    "amp_release": {"cc": 19, "label": "Amp Release", "aliases": ("amp release", "release")},
    "lfo_rate": {"cc": 24, "label": "LFO Rate", "aliases": ("lfo rate", "lfo speed")},
    "lfo_int": {"cc": 26, "label": "LFO Int", "aliases": ("lfo int", "lfo depth", "lfo amount")},
    "delay_time": {"cc": 30, "label": "Delay Time", "aliases": ("delay time",)},
    "delay_feedback": {"cc": 31, "label": "Delay Feedback", "aliases": ("delay feedback", "feedback")},
    "sync": {"cc": 80, "label": "Sync", "aliases": ("osc sync", "sync"), "toggle": True},
    "ring": {"cc": 81, "label": "Ring", "aliases": ("ring mod", "ring"), "toggle": True},
    "filter_pole": {"cc": 84, "label": "Filter Pole", "aliases": ("filter pole", "pole"), "toggle": True},
}

_SAFETY_BLOCK_PHANTOM_RE = re.compile(
    r"(?:\+\s*48\s*v|48\s*v\s*phantom|phantom\s*(?:power|\+?48\s*v)?)",
    re.IGNORECASE,
)
_SAFETY_BLOCK_DELETE_RE = re.compile(
    r"\b(?:delete|remove|erase|wipe|destroy|clear\s+project|clear\s+session)\b"
    r".{0,25}\b(?:track|tracks|clip|clips|scene|scenes|project|session|all)\b",
    re.IGNORECASE,
)

_TEMPO_RE = re.compile(
    r"(?:\b(?:at|in|to)\s+|tempo\s+(?:to\s+)?|bpm\s+(?:to\s+)?)(\d{2,3}(?:\.\d+)?)\s*bpm\b"
    r"|\b(?:set|change)\s+(?:the\s+)?(?:tempo|bpm)\s+(?:to\s+)?(\d{2,3}(?:\.\d+)?)\b"
    r"|\b(\d{2,3}(?:\.\d+)?)\s*bpm\b",
    re.IGNORECASE,
)

_PRIME_SESSION_RE = re.compile(
    r"\b(?:start\s+up\s+(?:a\s+)?project|new\s+project|prep(?:are)?\s+(?:the\s+)?session|"
    r"prime\s+(?:the\s+)?instruments?|arm\s+all(?:\s+instruments?)?|arm\s+every(?:thing|one)|"
    r"set\s+up\s+(?:to\s+)?record|ready\s+to\s+record)\b",
    re.IGNORECASE,
)

_DISARM_ALL_RE = re.compile(
    r"\b(?:disarm|unarm)\s+(?:all|every(?:thing|one)?)(?:\s+(?:tracks?|instruments?|channels?))?\b",
    re.IGNORECASE,
)

_SETUP_TRACKS_RE = re.compile(
    r"\b(?:initialize|init|build|create|set\s*up|setup|sync)\s+(?:the\s+|my\s+)?(?:studio|ableton|model\s*12)?\s*tracks?\b",
    re.IGNORECASE,
)

_OPEN_ABLETON_RE = re.compile(
    r"\b(?:open|launch|start|boot|fire\s+up)\s+(?:up\s+)?(?:a\s+)?(?:new\s+)?ableton(?:\s+(?:live|session|set|project))?\b"
    r"|\b(?:new|fresh)\s+ableton\s+(?:session|set|project)\b"
    r"|\bcreate\s+(?:a\s+)?(?:new|fresh)\s+ableton\s+(?:session|set|project)\b",
    re.IGNORECASE,
)

_DUPLICATE_TRACK_RE = re.compile(
    r"\b(?:duplicate|clone|double)\s+(?:the\s+|a\s+)?(.+?)(?:\s+(?:track|channel|layer))?\s*$"
    r"|\b(?:add\s+(?:another|a\s+second|a\s+new)|new|second)\s+(.+?)\s+(?:track|layer|channel)\b"
    r"|\badd\s+another\s+(.+?)\s*$",
    re.IGNORECASE,
)

_SCENE_FIRE_RE = re.compile(
    r"\b(?:fire|launch|trigger|play)\s+scene\s*(\d{1,2})\b",
    re.IGNORECASE,
)

_STOP_ALL_CLIPS_RE = re.compile(
    r"\bstop\s+all\s+clips\b",
    re.IGNORECASE,
)

_SESSION_RECORD_RE = re.compile(
    r"\b(?:trigger\s+)?session\s+(?:record|overdub)\b",
    re.IGNORECASE,
)

_TAP_TEMPO_RE = re.compile(
    r"\btap\s+tempo\b",
    re.IGNORECASE,
)

_ARRANGEMENT_LOOP_RE = re.compile(
    r"\b(?:arrangement\s+loop|loop\s+brace|loop\s+bracket)\s+(on|off)\b"
    r"|\bturn\s+(on|off)\s+(?:the\s+)?(?:arrangement\s+loop|loop\s+brace|loop\s+bracket)\b",
    re.IGNORECASE,
)

_MONITOR_MODE_RE = re.compile(
    r"\b(?:input\s+)?monitor(?:ing)?\s+(in|auto|off)\b",
    re.IGNORECASE,
)

_BEATBOX_RE = re.compile(
    r"\b(?:lay\s+down\s+(?:a\s+)?drum\s*beat|drop\s+(?:a\s+)?drum\s*beat|"
    r"record\s+(?:a\s+)?(?:\d+\s*[- ]?bars?\s+)?(?:beatbox|doumbek|drum\s*beat)|"
    r"capture\s+(?:a\s+)?(?:\d+\s*[- ]?bars?\s+)?(?:beatbox|doumbek|drum\s*beat)|"
    r"convert\s+(?:beatbox|doumbek|drums?)\s+to\s+(?:midi|drums)|"
    r"beatbox\s+to\s+(?:midi|drums)|doumbek\s+to\s+(?:midi|drums))\b",
    re.IGNORECASE,
)

_BARS_RE = re.compile(r"\b(\d{1,2})\s*[- ]?bars?\b", re.IGNORECASE)

_LOOPER_CONTEXT_RE = re.compile(
    r"\b(?:loop(?:er)?|rc[\s-]?500)\b",
    re.IGNORECASE,
)


def _clamp(value: int, low: int = 0, high: int = 127) -> int:
    return max(low, min(high, value))


def _parse_cc_value(raw_num: str, is_percent: bool) -> int:
    val = float(raw_num)
    if is_percent:
        val = max(0.0, min(100.0, val)) * 127.0 / 100.0
    return _clamp(int(round(val)), 0, 127)


def _add_unique_intent(intents: list[str], name: str) -> None:
    if name not in intents:
        intents.append(name)


def _add_osc(actions: list[dict[str, Any]], address: str, args: list[Any], label: str) -> None:
    actions.append({"address": address, "args": args, "label": label})


def _add_midi(
    actions: list[dict[str, Any]],
    device: str,
    channel: int,
    msg_type: str,
    number: int,
    value: int,
    label: str,
) -> None:
    actions.append(
        {
            "device": device,
            "channel": channel,
            "type": msg_type,
            "number": number,
            "value": value,
            "label": label,
        }
    )


def _strip_looper_track_phrases(text: str) -> str:
    """Remove RC-500 'loop track 1/2' clauses before matching Ableton track aliases."""
    return re.sub(
        r"\b(?:loop(?:er)?|rc[\s-]?500)\s+track\s*[12]\b|\btrack\s*[12]\s+loop\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )


def _match_track_indices(text: str) -> list[int]:
    """Find Ableton track indices mentioned by alias, longest alias first."""
    candidates: list[tuple[str, int]] = []
    for idx, info in TRACK_MAP.items():
        for alias in info["aliases"]:
            candidates.append((alias, idx))
    candidates.sort(key=lambda item: len(item[0]), reverse=True)

    masked = text.lower()
    matched: list[int] = []
    for alias, idx in candidates:
        pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)")
        if pattern.search(masked):
            if idx not in matched:
                matched.append(idx)
            masked = pattern.sub(" " * len(alias), masked)
    return matched


def _strip_wake_word(text: str, wake_words: tuple[str, ...]) -> tuple[bool, str]:
    """Strip a leading wake word prefix (longest match first) if present."""
    if not text or not wake_words:
        return False, text
    ordered = sorted((w.strip() for w in wake_words if w.strip()), key=len, reverse=True)
    if not ordered:
        return False, text
    alt = "|".join(re.escape(w) for w in ordered)
    pattern = re.compile(rf"^\s*(?:{alt})(?!\w)[\s,.:;!?-]*", re.IGNORECASE)
    match = pattern.match(text)
    if not match:
        return False, text
    return True, text[match.end() :].strip()


def _detect_drum_capture_source(low: str) -> int:
    """Resolve beatbox/doumbek input track: Track 6 (Ch 7) for mic 2/SM57/doumbek, else Track 5 (Ch 6)."""
    if re.search(r"\b(?:mic\s*1|sm58|ch(?:annel)?\s*6)\b", low):
        return 5
    if re.search(r"\b(?:mic\s*2|sm57|amp\s+mic|doumbek|ch(?:annel)?\s*7)\b", low):
        return 6
    return 5


def parse_studio_command(
    utterance: str,
    require_wake_word: bool = False,
    wake_words: tuple[str, ...] = DEFAULT_WAKE_WORDS,
    track_resolver: Callable[[int, int | None], list[int]] | None = None,
) -> dict[str, Any]:
    """Parse a natural-language studio command into deterministic OSC/MIDI/pipeline actions."""
    def _resolve(bp_idx: int, layer: int | None = None) -> list[int]:
        if track_resolver is None:
            return [bp_idx]
        return track_resolver(bp_idx, layer) or [bp_idx]
    raw_text = (utterance or "").strip()
    wake_word_detected, text = _strip_wake_word(raw_text, wake_words)
    low = text.lower()

    intents: list[str] = []
    osc_actions: list[dict[str, Any]] = []
    midi_actions: list[dict[str, Any]] = []
    pipeline_actions: list[dict[str, Any]] = []
    safety_notes: list[str] = []

    if not raw_text:
        return {
            "utterance": utterance,
            "cleaned_utterance": "",
            "wake_word_detected": False,
            "matched": False,
            "intents": intents,
            "summary": "No command recognized (empty utterance).",
            "osc_actions": osc_actions,
            "midi_actions": midi_actions,
            "pipeline_actions": pipeline_actions,
            "safety_notes": safety_notes,
        }

    if require_wake_word and not wake_word_detected:
        return {
            "utterance": utterance,
            "cleaned_utterance": text,
            "wake_word_detected": False,
            "matched": False,
            "intents": intents,
            "summary": "Ignored (no wake word in hands-free mode)",
            "osc_actions": osc_actions,
            "midi_actions": midi_actions,
            "pipeline_actions": pipeline_actions,
            "safety_notes": safety_notes,
        }

    if not text:
        return {
            "utterance": utterance,
            "cleaned_utterance": "",
            "wake_word_detected": wake_word_detected,
            "matched": False,
            "intents": intents,
            "summary": "Wake word detected, waiting for a command.",
            "osc_actions": osc_actions,
            "midi_actions": midi_actions,
            "pipeline_actions": pipeline_actions,
            "safety_notes": safety_notes,
        }

    # --- Hard safety guardrails (never delete tracks/clips or touch +48V) ---
    if _SAFETY_BLOCK_PHANTOM_RE.search(low):
        safety_notes.append(
            "Blocked +48V phantom power request: all studio mics are dynamic Shure SM58/SM57 "
            "and phantom power must stay OFF globally."
        )
    if _SAFETY_BLOCK_DELETE_RE.search(low):
        safety_notes.append(
            "Blocked destructive delete/clear request: voice commands are non-destructive "
            "and never delete tracks, clips, scenes, or projects."
        )

    # --- 1. Open Ableton / Tempo / Tap Tempo / Setup Studio Tracks ---
    open_ableton_matched = bool(_OPEN_ABLETON_RE.search(low)) and not _SAFETY_BLOCK_DELETE_RE.search(low)
    if open_ableton_matched:
        build_rig = bool(re.search(r"\b(?:new|fresh|session|set|project|rig)\b", low))
        _add_unique_intent(intents, "open_ableton_session")
        pipeline_actions.append(
            {
                "action": "open_ableton_session",
                "params": {"build_rig": build_rig},
                "label": (
                    "Open Ableton Live and prepare 9-track Studio Rig session"
                    if build_rig
                    else "Open Ableton Live"
                ),
            }
        )

    if _SETUP_TRACKS_RE.search(low) and not _SAFETY_BLOCK_DELETE_RE.search(low):
        _add_unique_intent(intents, "setup_studio_tracks")
        pipeline_actions.append(
            {
                "action": "setup_studio_tracks",
                "params": {"preset": "full_band"},
                "label": "Initialize & route 9 Model 12 + MIDI tracks in Ableton Live",
            }
        )

    dup_match = _DUPLICATE_TRACK_RE.search(low)
    if dup_match and not _SAFETY_BLOCK_DELETE_RE.search(low):
        dup_target = next((g for g in dup_match.groups() if g), "")
        dup_clean = _strip_looper_track_phrases(dup_target)
        dup_indices = _match_track_indices(dup_clean)
        if dup_indices:
            bp_idx = dup_indices[0]
            _add_unique_intent(intents, "duplicate_track")
            pipeline_actions.append(
                {
                    "action": "duplicate_track",
                    "params": {"blueprint_index": bp_idx},
                    "label": f"Duplicate {TRACK_MAP[bp_idx]['name']} layer",
                }
            )

    if _TAP_TEMPO_RE.search(low):
        _add_unique_intent(intents, "tap_tempo")
        _add_osc(osc_actions, "/live/song/tap_tempo", [], "Tap tempo")

    tempo_match = _TEMPO_RE.search(low)
    if tempo_match:
        raw_bpm = next(g for g in tempo_match.groups() if g is not None)
        bpm = max(40.0, min(260.0, float(raw_bpm)))
        if bpm != float(raw_bpm):
            safety_notes.append(f"Clamped BPM from {raw_bpm} to safe range {bpm:.1f} BPM.")
        _add_unique_intent(intents, "set_tempo")
        _add_osc(osc_actions, "/live/song/set/tempo", [float(bpm)], f"Set tempo to {bpm:g} BPM")

    # --- 2. Beatbox / Doumbek Drum Capture Pipeline ---
    beatbox_matched = bool(_BEATBOX_RE.search(low))
    if beatbox_matched:
        bars_match = _BARS_RE.search(low)
        bars = int(bars_match.group(1)) if bars_match else 2
        bars = max(1, min(16, bars))
        source_track = _detect_drum_capture_source(low)
        source_channel = source_track + 1
        source_label = "Ch 7 Mic 2 / SM57" if source_track == 6 else "Ch 6 Mic 1 / SM58"
        resolved_source = _resolve(source_track, 1)[0]
        resolved_target = _resolve(8, 1)[0]
        _add_unique_intent(intents, "capture_drum_beat")
        _add_osc(osc_actions, "/live/track/set/arm", [resolved_source, 1], f"Arm Track {resolved_source} ({source_label})")
        _add_osc(osc_actions, "/live/song/set/metronome", [1], "Turn metronome ON")
        pipeline_actions.append(
            {
                "action": "capture_drum_beat",
                "params": {
                    "bars": bars,
                    "source_track": resolved_source,
                    "source_channel": source_channel,
                    "target_track": resolved_target,
                    "clip_slot": 0,
                },
                "label": f"Capture {bars}-bar beatbox/doumbek on {source_label} -> Drum Rack Track {resolved_target + 1}",
            }
        )

    # --- 3. Disarm All vs Prime / Arm All Instruments ---
    if _DISARM_ALL_RE.search(low):
        _add_unique_intent(intents, "disarm_all")
        seen_disarm: set[int] = set()
        for idx in sorted(TRACK_MAP.keys()):
            for r_idx in _resolve(idx):
                if r_idx in seen_disarm:
                    continue
                seen_disarm.add(r_idx)
                _add_osc(osc_actions, "/live/track/set/arm", [r_idx, 0], f"Disarm Track {r_idx} ({TRACK_MAP[idx]['name']})")
    elif _PRIME_SESSION_RE.search(low):
        _add_unique_intent(intents, "prime_instruments")
        _add_osc(osc_actions, "/live/song/set/metronome", [1], "Turn metronome ON")
        seen_prime: set[int] = set()
        for idx in DEFAULT_INSTRUMENT_TRACKS:
            for r_idx in _resolve(idx):
                if r_idx in seen_prime:
                    continue
                seen_prime.add(r_idx)
                _add_osc(osc_actions, "/live/track/set/arm", [r_idx, 1], f"Arm Track {r_idx} ({TRACK_MAP[idx]['name']})")
        _add_midi(
            midi_actions,
            "BOSS RC-500",
            RC500_CHANNEL,
            "pc",
            0,
            0,
            "Recall BOSS RC-500 Memory 01 (PC 0 on Ch 14)",
        )
        safety_notes.append(
            "Left Track 7 (Ch 9/10 FX Send) unarmed to avoid empty bus noise; "
            "arm it explicitly when printing wet FX or loops."
        )

    # --- 4. BOSS RC-500 Voice Control (MIDI Ch 14) ---
    rc_handled = False
    if re.search(r"\b(?:undo|redo)\b.{0,15}\bloop\b|\bloop\b.{0,15}\b(?:undo|redo)\b|\bundo\s+last\b", low):
        _add_unique_intent(intents, "rc500_undo_redo")
        _add_midi(midi_actions, "BOSS RC-500", RC500_CHANNEL, "cc", 84, 127, RC500_CC_MAP["undo_redo"]["label"])
        rc_handled = True

    if re.search(r"\bstart\s+all\s+loops\b|\ball\s+loops\s+start\b|\ball\s+start\b", low):
        _add_unique_intent(intents, "rc500_all_start")
        _add_midi(midi_actions, "BOSS RC-500", RC500_CHANNEL, "cc", 85, 127, RC500_CC_MAP["all_start"]["label"])
        rc_handled = True

    if re.search(r"\b(?:loop\s+fx|scatter|vinyl\s+flick|repeat\s+fx)\b", low):
        _add_unique_intent(intents, "rc500_loop_fx")
        _add_midi(midi_actions, "BOSS RC-500", RC500_CHANNEL, "cc", 86, 127, RC500_CC_MAP["loop_fx"]["label"])
        rc_handled = True

    if re.search(r"\b(?:rc[\s-]?500|looper|loop)\s+rhythm\b|\btoggle\s+rhythm\b", low):
        _add_unique_intent(intents, "rc500_rhythm")
        _add_midi(midi_actions, "BOSS RC-500", RC500_CHANNEL, "cc", 87, 127, RC500_CC_MAP["rhythm_ps"]["label"])
        rc_handled = True

    mem_match = re.search(
        r"\b(?:rc[\s-]?500|looper|loop)\b.{0,20}\b(?:memory|bank|slot)\s*(\d{1,2})\b"
        r"|\b(?:memory|loop\s+slot)\s*(\d{1,2})\b"
        r"|\bload\s+loop\s*(\d{1,2})\b",
        low,
    )
    if mem_match:
        mem_num = int(next(g for g in mem_match.groups() if g is not None))
        if 1 <= mem_num <= 99:
            pc = mem_num - 1
            _add_unique_intent(intents, "rc500_memory")
            _add_midi(
                midi_actions,
                "BOSS RC-500",
                RC500_CHANNEL,
                "pc",
                pc,
                0,
                f"Recall BOSS RC-500 Memory {mem_num:02d} (PC {pc} on Ch 14)",
            )
            rc_handled = True
        else:
            safety_notes.append(f"BOSS RC-500 memory {mem_num} is out of range (valid: 1–99).")

    # Loop Track 1 / Track 2 punch/rec/play/stop
    rc_track_action_re = re.compile(
        r"\b(punch\s+in|overdub|record|rec|start|play|stop|pause)\b"
        r".{0,18}\b(?:loop(?:er)?|rc[\s-]?500)\s+track\s*([12])\b"
        r"|\b(?:loop(?:er)?|rc[\s-]?500)\s+track\s*([12])\b"
        r".{0,12}\b(punch\s+in|overdub|record|rec|start|play|stop|pause)\b",
        re.IGNORECASE,
    )
    for m in rc_track_action_re.finditer(low):
        verb = (m.group(1) or m.group(4) or "").lower()
        loop_trk = int(m.group(2) or m.group(3))
        if verb in ("punch in", "overdub", "record", "rec"):
            key = f"t{loop_trk}_rec_ply"
        else:
            key = f"t{loop_trk}_ply_stp"
        info = RC500_CC_MAP[key]
        _add_unique_intent(intents, f"rc500_{key}")
        _add_midi(midi_actions, "BOSS RC-500", RC500_CHANNEL, "cc", info["cc"], 127, info["label"])
        rc_handled = True

    # --- 5. Korg minilogue Voice Control (MIDI Ch 3) ---
    minilogue_context = bool(re.search(r"\b(?:minilogue|korg|cutoff|resonance|lfo|filter\s+pole|delay\s+feedback)\b", low))
    if minilogue_context:
        # Patch / Preset recall (1..100 -> PC 0..99)
        ml_patch = re.search(r"\b(?:minilogue|korg)\b.{0,20}\b(?:patch|preset|program)\s*(\d{1,3})\b", low)
        if ml_patch:
            patch_num = int(ml_patch.group(1))
            if 1 <= patch_num <= 100:
                pc = patch_num - 1
                _add_unique_intent(intents, "minilogue_patch")
                _add_midi(
                    midi_actions,
                    "Korg minilogue",
                    MINILOGUE_CHANNEL,
                    "pc",
                    pc,
                    0,
                    f"Recall Korg minilogue Patch {patch_num} (PC {pc} on Ch 3)",
                )
            else:
                safety_notes.append(f"Korg minilogue patch {patch_num} is out of range (valid: 1–100).")

        # CC parameters (longest aliases first to avoid 'cutoff' matching 'cutoff eg int')
        ml_params = sorted(
            [(alias, key, spec) for key, spec in MINILOGUE_CC_MAP.items() for alias in spec["aliases"]],
            key=lambda item: len(item[0]),
            reverse=True,
        )
        seen_ml_keys: set[str] = set()
        for alias, key, spec in ml_params:
            if key in seen_ml_keys:
                continue
            if spec.get("toggle"):
                m_toggle = re.search(
                    rf"(?<!\w){re.escape(alias)}\s+(?:to\s+)?(on|off|2[\s-]?pole|4[\s-]?pole|2|4|127|0)\b",
                    low,
                )
                if m_toggle:
                    tok = m_toggle.group(1).lower()
                    val = 0 if tok in ("off", "0", "2-pole", "2 pole", "2") else 127
                    seen_ml_keys.add(key)
                    _add_unique_intent(intents, f"minilogue_{key}")
                    _add_midi(
                        midi_actions,
                        "Korg minilogue",
                        MINILOGUE_CHANNEL,
                        "cc",
                        spec["cc"],
                        val,
                        f"Korg minilogue {spec['label']} -> {val} (CC {spec['cc']} on Ch 3)",
                    )
            else:
                m_val = re.search(
                    rf"(?<!\w){re.escape(alias)}\s+(?:to\s+|at\s+)?(\d{{1,3}}(?:\.\d+)?)\s*(%)?",
                    low,
                )
                if m_val:
                    val = _parse_cc_value(m_val.group(1), bool(m_val.group(2)))
                    seen_ml_keys.add(key)
                    _add_unique_intent(intents, f"minilogue_{key}")
                    _add_midi(
                        midi_actions,
                        "Korg minilogue",
                        MINILOGUE_CHANNEL,
                        "cc",
                        spec["cc"],
                        val,
                        f"Korg minilogue {spec['label']} -> {val} (CC {spec['cc']} on Ch 3)",
                    )

    # --- 6. Roland FA-08 Voice Control (MIDI Ch 1 / 2 / 10) ---
    fa_patch = re.search(
        r"\b(?:fa[\s-]?08|roland)\b.{0,24}\b(?:program|patch|preset|studio\s+set)\s*(\d{1,3})\b",
        low,
    )
    if fa_patch:
        prog_num = int(fa_patch.group(1))
        if 1 <= prog_num <= 128:
            fa_ch = 1
            if re.search(r"\bpart\s*2\b", low):
                fa_ch = 2
            elif re.search(r"\b(?:part\s*10|drum\s*kit|drums)\b", low):
                fa_ch = 10
            pc = prog_num - 1
            _add_unique_intent(intents, "fa08_program")
            _add_midi(
                midi_actions,
                "Roland FA-08",
                fa_ch,
                "pc",
                pc,
                0,
                f"Recall Roland FA-08 Program {prog_num} (PC {pc} on Ch {fa_ch})",
            )
        else:
            safety_notes.append(f"Roland FA-08 program {prog_num} is out of range (valid: 1–128).")

    # --- 7. Selective Track Arm / Disarm / Mute / Unmute / Solo / Unsolo ---
    # Split on clause conjunctions so "arm guitar and mute bass" stays separate.
    if not beatbox_matched and not _DISARM_ALL_RE.search(low):
        cleaned_for_tracks = _strip_looper_track_phrases(low)
        clauses = re.split(r"\b(?:and|then|also)\b|[,;]", cleaned_for_tracks)
        seen_track_ops: set[tuple[str, int]] = set()
        for clause in clauses:
            if not clause.strip():
                continue
            if re.search(r"\b(?:all\s+instruments?|all\s+tracks?|every(?:thing|one))\b", clause):
                continue
            if _SAFETY_BLOCK_DELETE_RE.search(clause):
                continue
            if re.search(r"\b(?:patch|preset|program|cutoff|resonance|lfo|delay|attack|decay|sustain|release|memory)\b", clause):
                continue

            verb_spec: tuple[str, str, int] | None = None
            if re.search(r"\b(?:disarm|unarm)\b", clause):
                verb_spec = ("disarm", "arm", 0)
            elif re.search(r"\b(?:arm|record[\s-]enable)\b", clause):
                verb_spec = ("arm", "arm", 1)
            elif re.search(r"\bunmute\b", clause):
                verb_spec = ("unmute", "mute", 0)
            elif re.search(r"\bmute\b", clause):
                verb_spec = ("mute", "mute", 1)
            elif re.search(r"\bunsolo\b", clause):
                verb_spec = ("unsolo", "solo", 0)
            elif re.search(r"\bsolo\b", clause):
                verb_spec = ("solo", "solo", 1)

            if verb_spec is None:
                continue

            intent_verb, osc_prop, osc_val = verb_spec
            track_indices = _match_track_indices(clause)
            layer_match = re.search(r"\b(?:layer|copy)\s*(\d+)\b", clause)
            layer_num = int(layer_match.group(1)) if layer_match else None
            for idx in track_indices:
                for r_idx in _resolve(idx, layer_num):
                    if (osc_prop, r_idx) in seen_track_ops:
                        continue
                    seen_track_ops.add((osc_prop, r_idx))
                    _add_unique_intent(intents, f"{intent_verb}_track")
                    _add_osc(
                        osc_actions,
                        f"/live/track/set/{osc_prop}",
                        [r_idx, osc_val],
                        f"{intent_verb.capitalize()} Track {r_idx} ({TRACK_MAP[idx]['name']})",
                    )

    # --- 8. Metronome / Click / Arrangement Loop / Monitoring ---
    loop_match = _ARRANGEMENT_LOOP_RE.search(low)
    if loop_match:
        tok = (loop_match.group(1) or loop_match.group(2) or "").lower()
        val = 1 if tok == "on" else 0
        _add_unique_intent(intents, "loop_on" if val else "loop_off")
        _add_osc(osc_actions, "/live/song/set/loop", [val], f"Turn arrangement loop {'ON' if val else 'OFF'}")

    mon_match = _MONITOR_MODE_RE.search(low)
    if mon_match:
        mode_word = mon_match.group(1).lower()
        mon_val = {"in": 0, "auto": 1, "off": 2}[mode_word]
        if re.search(r"\ball(?:\s+(?:audio|input|model\s*12)?\s*tracks?)?\b", low):
            _add_unique_intent(intents, "set_monitoring")
            seen_mon: set[int] = set()
            for idx in range(8):
                for r_idx in _resolve(idx):
                    if r_idx in seen_mon:
                        continue
                    seen_mon.add(r_idx)
                    _add_osc(
                        osc_actions,
                        "/live/track/set/current_monitoring_state",
                        [r_idx, mon_val],
                        f"Set Track {r_idx} ({TRACK_MAP[idx]['name']}) monitoring {mode_word.upper()}",
                    )
        else:
            mon_tracks = _match_track_indices(_strip_looper_track_phrases(low))
            if mon_tracks:
                _add_unique_intent(intents, "set_monitoring")
                seen_mon2: set[int] = set()
                for idx in mon_tracks:
                    for r_idx in _resolve(idx):
                        if r_idx in seen_mon2:
                            continue
                        seen_mon2.add(r_idx)
                        _add_osc(
                            osc_actions,
                            "/live/track/set/current_monitoring_state",
                            [r_idx, mon_val],
                            f"Set Track {r_idx} ({TRACK_MAP[idx]['name']}) monitoring {mode_word.upper()}",
                        )

    if re.search(r"\b(?:turn\s+off|disable|mute|stop)\s+(?:the\s+)?(?:click|metronome)\b|\b(?:click|metronome)\s+off\b", low):
        _add_unique_intent(intents, "metronome_off")
        _add_osc(osc_actions, "/live/song/set/metronome", [0], "Turn metronome OFF")
    elif re.search(r"\b(?:turn\s+on|enable|start)\s+(?:the\s+)?(?:click|metronome)\b|\b(?:click|metronome)\s+on\b", low):
        _add_unique_intent(intents, "metronome_on")
        _add_osc(osc_actions, "/live/song/set/metronome", [1], "Turn metronome ON")

    # --- 9. Capture MIDI, Scenes, Clips, Undo & Transport ---
    if re.search(r"\bcapture\s+midi\b", low):
        _add_unique_intent(intents, "capture_midi")
        _add_osc(osc_actions, "/live/song/capture_midi", [], "Capture recent MIDI performance")

    scene_match = _SCENE_FIRE_RE.search(low)
    scene_fired = False
    if scene_match:
        scene_num = int(scene_match.group(1))
        if 1 <= scene_num <= 16:
            scene_idx = scene_num - 1
            _add_unique_intent(intents, "fire_scene")
            _add_osc(osc_actions, "/live/scene/fire", [scene_idx], f"Fire Scene {scene_num}")
            scene_fired = True
        else:
            safety_notes.append(f"Scene {scene_num} is out of range (valid: 1–16).")

    stop_all_clips = bool(_STOP_ALL_CLIPS_RE.search(low))
    if stop_all_clips:
        _add_unique_intent(intents, "stop_all_clips")
        _add_osc(osc_actions, "/live/song/stop_all_clips", [], "Stop all playing clips")

    session_rec = bool(_SESSION_RECORD_RE.search(low))
    if session_rec:
        _add_unique_intent(intents, "session_record")
        _add_osc(osc_actions, "/live/song/trigger_session_record", [], "Trigger Session Record / Overdub")

    if (
        not rc_handled
        and not re.search(r"\b(?:loop(?:er)?|rc[\s-]?500)\b", low)
        and re.search(r"\bundo\b", low)
    ):
        _add_unique_intent(intents, "ableton_undo")
        _add_osc(osc_actions, "/live/song/undo", [], "Undo last Ableton action")

    if not beatbox_matched:
        if not session_rec and re.search(r"\b(?:start\s+recording|roll\s+tape|record\s+now|hit\s+record)\b", low):
            _add_unique_intent(intents, "start_recording")
            _add_osc(osc_actions, "/live/song/set/record_mode", [1], "Enable Arrangement Record Mode")
            _add_osc(osc_actions, "/live/song/start_playing", [], "Start transport playback")
        elif not rc_handled and not scene_fired and re.search(r"\b(?:start\s+playback|hit\s+play|press\s+play|play)\b", low):
            _add_unique_intent(intents, "start_playback")
            _add_osc(osc_actions, "/live/song/start_playing", [], "Start transport playback")

        if (
            not rc_handled
            and not stop_all_clips
            and not re.search(r"\b(?:click|metronome|rhythm|loop(?:er)?|rc[\s-]?500)\b", low)
        ):
            if re.search(r"\b(?:stop\s+playback|stop\s+recording|stop\s+transport|halt|stop)\b", low):
                _add_unique_intent(intents, "stop_playback")
                _add_osc(osc_actions, "/live/song/stop_playing", [], "Stop transport playback")

    matched = bool(intents)
    if matched:
        labels = [a["label"] for a in osc_actions] + [a["label"] for a in midi_actions] + [a["label"] for a in pipeline_actions]
        summary = f"Matched {', '.join(intents)} ({len(labels)} action{'s' if len(labels) != 1 else ''})."
    elif safety_notes:
        summary = "Command blocked by studio safety guardrails."
    else:
        summary = f"No deterministic studio command matched: {text!r}"

    return {
        "utterance": utterance,
        "cleaned_utterance": text,
        "wake_word_detected": wake_word_detected,
        "matched": matched,
        "intents": intents,
        "summary": summary,
        "osc_actions": osc_actions,
        "midi_actions": midi_actions,
        "pipeline_actions": pipeline_actions,
        "safety_notes": safety_notes,
    }


def execute_command(
    utterance: str,
    osc: AbletonOSCClient,
    execute_osc: bool = True,
    require_wake_word: bool = False,
    wake_words: tuple[str, ...] = DEFAULT_WAKE_WORDS,
    track_resolver: Callable[[int, int | None], list[int]] | None = None,
) -> dict[str, Any]:
    """Parse ``utterance`` and optionally dispatch OSC actions via ``osc``."""
    parsed = parse_studio_command(
        utterance,
        require_wake_word=require_wake_word,
        wake_words=wake_words,
        track_resolver=track_resolver,
    )
    osc_results: list[dict[str, Any]] = []
    if execute_osc:
        for action in parsed["osc_actions"]:
            osc_results.append(osc.send(action["address"], action["args"]))
    parsed["osc_results"] = osc_results
    return parsed
