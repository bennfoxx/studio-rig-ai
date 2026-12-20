# TASCAM Model 12 — Quick Reference

Verified from `model-12_owners_manual_vh4.md`, `model-12_daw_control_manual_vc.md`, and `model-12_daw_control_correspondence_table.md`.

## Recommended Studio Channel Assignment

| Channel | Source | Input Type | Switches |
|---|---|---|---|
| **Ch 1** | Vocal / Instrument Mic | XLR | `+48V` **ONLY** if condenser mic; `INST` OFF; `MODE` = `LIVE` |
| **Ch 2** | Electric Guitar Pedalboard | 1/4" TS/TRS | `INST` ON if direct hi-Z (OFF if buffered/line-level amp sim); `MODE` = `LIVE` |
| **Ch 3** | Electric Bass | 1/4" TS | `INST` ON (passive) / check gain (active); `MODE` = `LIVE` |
| **Ch 4** | Korg minilogue (mono) | 1/4" TS line | `INST` OFF; `MODE` = `LIVE` |
| **Ch 5** | Casio ToneBank (mono) | 1/4" TS line | `INST` OFF; `MODE` = `LIVE` |
| **Ch 6** | Line 6 POD (mono) | 1/4" TS line | `INST` OFF; `MODE` = `LIVE` |
| **Ch 7/8** | Roland FA-08 L/R | Dual 1/4" TS stereo | `MODE` = `LIVE` |
| **Ch 9/10** | BOSS RC-500 Loop Return | Dual 1/4" TS stereo | `MODE` = `LIVE`; **`SUB` MUST BE OFF**; `MAIN` ON |
| **USB 11/12** | Ableton Master Stereo Mix | USB Return / MAIN MIX | Internal |

## Critical `SUB → RC-500 → Ch 9/10` Anti-Feedback Checklist

1. **Ch 9/10 `SUB` switch:** **OFF (unpressed)** — pressing it sends RC-500 output back into `SUB OUTPUT` → RC-500 input = instant feedback howl.
2. **SUB Master `MAIN` switch (next to `SUB` fader, manual p. 24):** **OFF (unpressed)** — prevents `SUB` bus from doubling directly into `MAIN MIX L/R` alongside `Ch 9/10`.
3. **Sending an instrument to the looper:** Push that channel's **`SUB`** switch IN (and keep `MAIN` ON if you want live dry monitoring; keep `RC-500` dry-through off or muted? *Check RC-500 quick reference*). To stop sending that instrument to the looper, unpress its `SUB` switch.
4. **Recording clean into Ableton:** Open `MENU → MIXER → MTR/USB SEND POINT`:
   - `PRE COMP` (default): cleanest dry/unprocessed multitracks into Ableton (best for re-mixing later).
   - `POST COMP`: prints Model 12 one-knob compressor.
   - `POST EQ`: prints Model 12 3-band EQ + compressor.
   - Tip: Press **`F4`** inside that screen to change all channels at once.

## USB Audio & MIDI Settings

- **USB Audio:** 12-in / 10-out, **24-bit / 48 kHz** via rear USB-C port (connect to M1 Mac Mini).
- **5-pin DIN MIDI IN/OUT (Owner's Manual p. 54):**
  - `MENU → MIDI → MIDI TIME CODE` and `MIDI CLOCK/SPP`: **OFF** when Ableton Live is clock master (or turn ON only if driving external gear directly from Model 12 SD multitrack recorder!).
- **DAW Control Mode (Mackie Control / MCU) for Ableton Live:**
  - Verified supported on Ableton Live per `model-12_daw_control_correspondence_table.md`:
    - Channel faders `1–6`, `7/8`, `9/10`, `FX` fader (master fader), `PAN`, `REC`, `MUTE`, `SOLO`
    - Transport (`■`, `▶/II`, `●`, `◀◀`, `▶▶`), `MULTI JOG` locate
    - `F2/F3/F4` buttons on both `TRACK` and `MARKER` screens
  - Remember: in `PC` return mode (`MODE = PC`), channels play audio coming back from Ableton Live tracks instead of live analog inputs.

## Common Troubleshooting

- **No sound in Ableton:** Check `MODE` switch (`LIVE` sends input jacks to Ableton USB), verify `GAIN` knob makes green `SIG` LED blink, verify macOS mic permission is granted to Ableton Live.
- **Can hear live audio in speakers, no signal in Ableton:** macOS Privacy → Microphone permission blocked, or Ableton Input Config doesn't enable `1–12`.
- **Feedback / harsh phasy doubling when looping:** Check Ch 9/10 `SUB` button is OFF, `SUB→MAIN` is OFF, and RC-500 `INST IN` dry routing isn't doubling your live channel.
