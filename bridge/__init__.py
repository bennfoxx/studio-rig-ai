"""Local studio bridge: AbletonOSC, deterministic intents, Whisper STT, and drum-to-MIDI."""

from .drum_capture import (
    DRUM_PITCH_HAT,
    DRUM_PITCH_KICK,
    DRUM_PITCH_SNARE,
    build_ableton_drum_clip_messages,
    synthesize_test_beat_wav,
    wav_to_drum_notes,
)
from .intents import (
    DEFAULT_WAKE_WORDS,
    MINILOGUE_CC_MAP,
    RC500_CC_MAP,
    TRACK_MAP,
    execute_command,
    parse_studio_command,
)
from .osc_client import AbletonOSCClient, decode_osc_packet, encode_osc_message
from .ptt_whisper import (
    compute_wav_levels,
    detect_stt_backends,
    list_audio_input_devices,
    transcribe_audio_bytes,
)

__all__ = [
    "AbletonOSCClient",
    "DEFAULT_WAKE_WORDS",
    "DRUM_PITCH_HAT",
    "DRUM_PITCH_KICK",
    "DRUM_PITCH_SNARE",
    "MINILOGUE_CC_MAP",
    "RC500_CC_MAP",
    "TRACK_MAP",
    "build_ableton_drum_clip_messages",
    "compute_wav_levels",
    "decode_osc_packet",
    "detect_stt_backends",
    "encode_osc_message",
    "execute_command",
    "list_audio_input_devices",
    "parse_studio_command",
    "synthesize_test_beat_wav",
    "transcribe_audio_bytes",
    "wav_to_drum_notes",
]
