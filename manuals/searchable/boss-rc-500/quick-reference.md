# BOSS RC-500 Loop Station — Quick Reference

Verified from `rc-500_owners_manual_en.md` and `rc-500_parameter_guide_en.md`.

## Recommended Studio Defaults (Global Looper on `SUB → Ch 9/10`)

- **Audio In:** TASCAM Model 12 `SUB OUTPUT L/R` → RC-500 `INST IN A/MONO` & `B` (stereo).
- **Audio Out:** RC-500 `OUTPUT A/MONO` & `B` → TASCAM Model 12 `Ch 9/10` (`SUB` **OFF**, `MAIN` **ON**).
- **MIDI Connection:** **USB-MIDI** directly to M1 Mac Mini hub (recommended — avoids needing 3.5 mm TRS-A MIDI adapters), OR 3.5 mm **TRS Type-A** MIDI cable to DIN interface.
- **Menu → SETUP → MIDI (Parameter Guide p. 13):**
  - `RX CTL CH`: **`14`** (dedicated channel; avoids FA-08/minilogue/drums)
  - `OMNI`: **`OFF`** (strictly listen only on Ch 14)
  - `RX NOTE CH`: **`10`** (default — plays RC-500 internal drums if triggered)
  - `TX CH`: **`RX CTL`** (follows Ch 14)
  - `SYNC CLOCK`: **`USB`** (explicitly lock to Ableton! Note: `AUTO` prioritizes `MIDI > USB > internal`)
  - `CLOCK OUT`: **`OFF`** (prevents clock loops back to Ableton)
  - `SYNC START`: **`OFF`** or **`RHYTHM`** (prevents unexpected loop start every time you press Play in Ableton; set `ALL` only if you intentionally want Ableton Play to fire RC-500 Track 1+2!)
  - `PC OUT`: **`OFF`** (prevents unintended patch changes on synths)
  - `MIDI THRU` / `USB THRU`: **`OFF`**

## Preventing Dry Signal Doubling (`SETUP → INPUT`, p. 14)

- **`PHANTOM`:** **`OFF`** (Model 12 `SUB` sends line-level, not a condenser mic).
- **`INST IN`:**
  - `OUT-A&B` (default): passes live dry audio straight through from `INST IN` → `OUTPUT A/B`. If you ALSO have `MAIN` ON on your Model 12 input channels, you will hear dry audio **twice** (phasey/louder)!
  - **Cleanest Dual-Mode Rule:** Either leave `MAIN` **OFF** on instruments while sending `SUB` → RC-500 (`OUT-A&B`), **OR** set `INST IN = OFF` if you only want *recorded loops* returning on Ch 9/10 while monitoring dry instruments on Ch 1–8 (`MAIN` ON). *Verify on hardware that `INST IN = OFF` mutes dry pass-through only (or test with a short tap) — note `RHYTHM` also has `OUT-A&B` / `LOOP` / `OFF`.*
- **`RHYTHM`:** Set to `OUT-A&B` to hear RC-500 drum guide on Ch 9/10, or `OFF` when using Ableton/FA-08 drums.

## Remote Control via Web MIDI / Ableton (`ASSIGN 1–8`, pp. 9–11)

The RC-500 supports **8 customizable `ASSIGN` slots per Memory**, accepting external **`CC #1–31`** and **`CC #64–95`**. Suggested studio template (save on Memory 01 and copy across Jam templates):

| Slot | Source (Ch 14) | Target | Voice / Web Action |
|---|---|---|---|
| ASSIGN 1 | `CC 80` | `T1 REC/PLY` | Record / Play / Overdub Track 1 |
| ASSIGN 2 | `CC 81` | `T2 REC/PLY` | Record / Play / Overdub Track 2 |
| ASSIGN 3 | `CC 82` | `T1 PLY/STP` | Start / Stop Track 1 |
| ASSIGN 4 | `CC 83` | `T2 PLY/STP` | Start / Stop Track 2 |
| ASSIGN 5 | `CC 84` | `UNDO/REDO` | Undo / Redo last overdub |
| ASSIGN 6 | `CC 85` | `ALL START` | Start Track 1 + 2 together |
| ASSIGN 7 | `CC 86` | `LOOP FX` | Toggle Scatter / Repeat / Shift / Vinyl Flick |
| ASSIGN 8 | `CC 87` | `RHYTHM P/S` | Toggle RC-500 internal rhythm |

*(Note: Program Change `0–98` on `RX CTL CH` switches between RC-500 Memories `01–99`.)*
