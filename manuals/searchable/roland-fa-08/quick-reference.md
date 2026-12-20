# Roland FA-08 — Quick Reference

Verified from `fa-08_reference_manual_en.md`, `fa-08_daw_workflow_guide_en.md`, and `fa-08_ver20_addendum_en.md`.

## Recommended Studio Defaults

- **Audio Output:** `MAIN OUTPUT L/R` (1/4" TS stereo) → TASCAM Model 12 **`Ch 7/8`** (`MODE = LIVE`).
- **USB Driver Mode (Important for M1 Mac Mini!):**
  - `MENU → SYSTEM → USB → USB Driver`:
    - **`GENERIC`**: **Class-compliant USB-MIDI** — works natively on Apple Silicon M1 Mac Mini with zero drivers! (Audio travels cleanly over analog `MAIN OUT L/R` → Model 12 `Ch 7/8`, keeping ONE unified audio interface clock on Model 12!)
    - **`VENDOR`**: Required only if you want FA-08 USB-audio; check Roland support for Apple Silicon macOS driver version before enabling.
- **MIDI Clock & Sync (Reference Manual, System → MIDI):**
  - `Sync Mode`: **`SLAVE`** (locks FA-08 onboard 16-track sequencer, arpeggiator, and tempo-synced MFX to Ableton Live!).
  - `Clock Source`: **`USB`** (if connected via USB to Mac Mini) or **`MIDI`** (if driven by 5-pin DIN).
  - `Sync Output`: **`OFF`** (prevents clock loops).
  - `Local Switch`: `ON` when playing FA-08 directly into Model 12 Ch 7/8; turn **`OFF`** when using FA-08 strictly as a MIDI controller / in DAW Control Mode (so keys don't double-trigger!).

## Suggested MIDI Channel Architecture (16-Part Studio Set)

FA-08 Studio Sets hold **16 simultaneous parts** (default: Parts 1–16 = MIDI Ch 1–16). To avoid collisions with other gear in the room:

| MIDI Ch | Recommended Use | Notes |
|---:|---|---|
| **Ch 1** | FA-08 Main Keyboard (Piano / EP / Keys) | Primary live part |
| **Ch 2** | FA-08 Lead / Pad / Strings / Layer | Optional split/layer or Ableton MIDI track |
| **Ch 3** | *(Reserved for Korg minilogue)* | Disable Rx on FA-08 Studio Set Part 3! |
| **Ch 4** | *(Reserved for Casio ToneBank)* | Disable Rx on FA-08 Studio Set Part 4! |
| **Ch 10** | FA-08 Drums (SuperNATURAL / PCM Kit) | Trigger directly from Ableton Drum track or pads |
| **Ch 14** | *(Reserved for BOSS RC-500)* | Disable Rx on FA-08 Studio Set Part 14! |

*(Tip: Mute/turn off `MIDI Rx` on Parts 3, 4, and 14 inside your template Studio Set and save it as `USER 001: STUDIO RIG` so Ableton never triggers unwanted FA-08 notes while addressing other gear!)*

## DAW Control Mode & Ver 2.0 Features

- Press **`[DAW CONTROL]`** to enter DAW controller mode (maps transport, knobs, and pads). Note `CONTROL MAP` includes Logic Pro, SONAR, Cubase, and **`USER`** (Mackie/CC mode for Ableton Live when not using Model 12 MCU!).
- **Pad Mode (`[PAD MODE]`):** Can trigger **Sampler Pads** (SD card samples), **Mute/Solo Parts 1–16**, **Keyboard Switch Groups** (Ver. 2.0 seamless Sound Remain switching!), or **MIDI Note Pads** for drums.
- **Exporting Onboard Sequencer Ideas to Ableton:** `MENU → SONG EXPORT → WAV(Multitrack)` or `MIDI (SMF)` writes every track cleanly to the SD card!

## Common Troubleshooting

- **Onboard sequencer tempo won't match Ableton:** Confirm `System → MIDI → Sync Mode = SLAVE` and `Clock Source = USB` (matching Ableton's enabled Sync output).
- **Double-triggered/phasy piano sound:** `Local Switch` is `ON` while Ableton track Monitoring is `In` or `Auto` and echoing MIDI back to FA-08. Set Monitoring to `Off` while recording, or set `Local Switch = OFF`.
