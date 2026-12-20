# TASCAM Model 12 — Quick Reference

Verified from `model-12_owners_manual_vh4.md`, `model-12_daw_control_manual_vc.md`, and `model-12_daw_control_correspondence_table.md`.

## Recommended Dual-Bus Studio Channel Assignment

| Channel | Source | Input Type | Key Strip Settings |
|---|---|---|---|
| **Ch 1** | **Shure SM58** (Vocals / Voice Commands / Beatbox) | XLR | **`+48V` OFF** · `LOW CUT` (100 Hz) ON · `INST` OFF · `MODE` = `LIVE` |
| **Ch 2** | **Guitar** (front-end pedals *or* **Shure SM57** on Amp / Doumbek) | 1/4" or XLR | `INST` ON only if direct passive guitar · **`+48V` OFF** · `MODE` = `LIVE` |
| **Ch 3** | **Electric Bass** | 1/4" TS | `INST` ON (passive) · `MODE` = `LIVE` |
| **Ch 4** | **Korg minilogue** (mono) | 1/4" TS line | `INST` OFF · `MODE` = `LIVE` |
| **Ch 5** | **Casio ToneBank** (CT-6xx mono) | 1/4" TS line | `INST` OFF · `MODE` = `LIVE` |
| **Ch 6** | **Global Pedal FX Return** *(from `AUX OUTPUT 1`)* | 1/4" TS line | `INST` OFF · `MODE` = `LIVE` · **`AUX 1` knob = `0` (MANDATORY!)** · `MAIN` ON |
| **Ch 7/8** | **Roland FA-08 L/R** | Dual 1/4" TS | `MODE` = `LIVE` |
| **Ch 9/10** | **BOSS RC-500 Loop Return** | Dual 1/4" TS | `MODE` = `LIVE` · **`SUB` MUST BE OFF** · `MAIN` ON |
| **USB 11/12** | **Ableton Master Stereo Mix** | USB Return / MAIN MIX | Internal |

> **Global Phantom Rule:** Because all mics are dynamic **Shure SM58 / SM57** and Model 12's `PHANTOM +48V` switch powers **all** rear XLRs (`1–10`) at once (manual p. 22), keep **`PHANTOM +48V` permanently OFF**. Use `MENU → MIXER → GAIN BOOST` (`+6 dB` / `+12 dB`, p. 56) only if quiet spoken commands or hand percussion need extra trim.

## Dual Global Loops: Anti-Feedback & Menu Setup

1. **Global Looper (`SUB OUTPUT L/R → BOSS RC-500 → Ch 9/10`):**
   - **`Ch 9/10` `SUB` switch = OFF** (prevents instant RC-500 feedback howl).
   - **`SUB` Master strip `MAIN` switch = OFF** (p. 24 — prevents dry `SUB` doubling into `MAIN`).
2. **Global External Pedal FX Bus (`AUX OUTPUT 1 → Pedals → Ch 6`):**
   - **Use `AUX 1`, NOT `AUX 2`:** Plugging a jack into `AUX OUTPUT 2` **disables the Model 12's internal Reverb/Delay processor** (manual p. 25)! Using `AUX 1` gives you external pedals (`AUX 1` knob) *plus* onboard digital FX (`AUX 2/FX` knob) at the same time.
   - **Set `AUX 1` to Post-Fader (p. 57):** `MENU → MIXER → AUX1 SEND → POST FADER` (lights front `POST` LED).
   - **Keep `AUX 1` Master knob modest (~9–10 o'clock)** so `+4 dBu` line output doesn't overload guitar pedals, and keep **`Ch 6` `AUX 1` knob at `0`** (unless deliberately doing subtle dub-delay self-oscillation!).
3. **Cross-Bus Figure-8 Rule (`Ch 9/10 AUX 1` vs `Ch 6 SUB`):**
   - To **record wet pedals into the RC-500**, engage **`Ch 6 SUB = ON`** and keep **`Ch 9/10 AUX 1 = 0`**.
   - To **send an existing RC-500 loop through live pedals**, keep **`Ch 6 SUB = OFF`** and turn **`Ch 9/10 AUX 1` UP**.
   - **Never activate both at once** (creates a figure-8 feedback loop through both buses!).
4. **Channel-Only Pedals (`INSERT 1 & 2`, p. 25):** Rear `INSERT 1` and `INSERT 2` jacks (`TRS: Tip = Send, Ring = Return`) let you dedicate an EQ or compressor pedal (e.g., MXR 6-Band EQ) to `Ch 1` or `Ch 2` without using the global FX bus.
5. **Clean Multitracks to Ableton (p. 55):** `MENU → MIXER → MTR/USB SEND POINT → PRE COMP` (press **`F4`** for all channels).

## USB Audio & DAW Control

- **Direct USB-C Connection (p. 25):** Plug Model 12 **directly** into an M1 Mac Mini port (not via a USB hub) for glitch-free 12-in/10-out `24-bit / 48 kHz` audio; put USB-MIDI synths on the hub.
- **5-pin DIN MIDI (p. 54):** Set `MIDI TIME CODE` and `MIDI CLOCK/SPP` = **`OFF`** when Ableton Live is clock master; connect `MIDI OUT` → Casio ToneBank `MIDI IN`.
- **DAW Control (`MCU`):** Full Ableton Live fader, pan, rec/mute/solo, transport, jog, and marker/track `F2–F4` support.
