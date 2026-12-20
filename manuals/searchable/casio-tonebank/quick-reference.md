# Casio ToneBank (CT-650 / CT-660 / CT-655) — Quick Reference

> **Verify Exact Model Badge:** The top keyboard in Photo 1 displays `465 SOUND TONE BANK` and `Pulse Code Modulation`. Visually it belongs to the late-1980s Casio CT-6xx ToneBank family (`CT-650`, `CT-660`, or `CT-655` sibling). Read the model number printed on the right speaker grille and keep the matching PDF.

## PDF Extraction Note

- **`casio_ct-660_owners_manual_en.pdf`**: Has an OCR text layer (**fully searchable** — 44 MIDI references extracted!).
- **`casio_ct-650_owners_manual_en.pdf`**: Scanned image PDF without embedded OCR text (kept intact in `manuals/pdfs/casio-tonebank/` for visual reference).
- **`casio_ct-655_owners_manual_en.pdf`**: Partially OCR'd; check PDF pages visually for MIDI charts if it turns out to be a CT-655.

## Verified MIDI Facts (from CT-660 Manual)

- **Rear Panel:** 5-pin DIN **`MIDI IN / OUT / THRU`**, **Output Jacks (`L/R`)**, Sustain jack, Foot Volume jack, Headphone jack, Tuning control (`A4 = 442 Hz ±30 cents` — **important:** check tuning knob if Casio sounds slightly sharp against modern 440 Hz synths/guitars!).
- **Enable MIDI Mode:** Flip the **`Chord / MIDI` selector switch to `MIDI`**.
- **Setting MIDI Basic Channel (Single-Channel Mode 3 — Omni Off, Poly):**
  - With `Chord/MIDI` set to `MIDI`, press one of the **channel select pads (`1–4`)** (normally sound-effect pads) to assign the MIDI basic channel.
- **Recommended Studio Slot:**
  - **Audio:** Line Out `L/MONO` (or dual L/R if freeing up a stereo pair later) → Model 12 **`Ch 5`** (`INST` OFF, `MODE = LIVE`).
  - **MIDI Channel:** **`Ch 4`** (using a USB-to-DIN MIDI cable or daisy-chained from an interface `THRU`; keep Model 12 `MIDI OUT` available or use a cheap 4x4 USB-MIDI hub like CME H4MIDI/MIDI Solutions/MOTU Micro Lite).
- **Hidden Gem:** Built-in percussion sounds are mapped to specific keyboard keys and can be triggered over MIDI!
