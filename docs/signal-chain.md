# Universal Signal Chain (Audio + Dual Global Loops + MIDI)

Upgrades the baseline diagram (`docs/diagrams/current-signal-chain.svg`) into a **dual-bus studio rig** (`docs/diagrams/universal-signal-chain.svg`):
1. **Global Stereo Looper (`SUB → BOSS RC-500 → Ch 9/10`)** — any instrument can jump in or out of the looper with its `SUB` button.
2. **Global External Pedal FX Chain (`AUX 1 [POST FADER] → Pedals → Ch 6`)** — replacing the unused Line 6 POD on **Ch 6** turns your extra pedals into a studio-wide FX send for **every instrument, vocal, synth, drum machine, or even the RC-500 loop itself**, while leaving **`AUX 2 / FX` untouched so the Model 12's internal Reverb/Delay still works!**
3. **All Dynamic Studio Mics (`Shure SM58 / SM57`)** — **`PHANTOM +48V` stays permanently OFF** across the entire studio.
4. **3-Mic Studio Layout (Isolated Command Mic)** — Two dynamic Shure mics feed **TASCAM Model 12** (`Ch 1` SM58, `Ch 2` SM57) for music & beatbox/doumbek tracking, while a **3rd dedicated voice-command mic** plugs directly into the **M1 Mac Mini** via an isolated 1-channel USB interface (e.g., Focusrite Scarlett Solo / Shure MVX2U / Vocaster) or USB mic — **never routed into Model 12 or studio monitors** — enabling **Always-Live Hands-Free Voice Control** (`autoGainControl: false` + close-talk RMS gate + `"studio, ..."` wake word) alongside Push-to-Talk.

---

## 1. Audio Signal Flow & Channel Strip Map

![Universal Signal Chain](diagrams/universal-signal-chain.svg)

| Model 12 Ch | Source | Input | `INST` | `+48V` | `MODE` | `MAIN` | `SUB` (to RC-500) | `AUX 1` (to Global Pedals) |
|---|---|---|---|---|---|---|---|---|
| **Ch 1** | **Shure SM58** (Vocals / Beatbox) | XLR | OFF | **OFF** | `LIVE` | ON | Toggle per jam | Dial to taste |
| **Ch 2** | **Electric Guitar** (core drive/wah board *or* **SM57** on guitar amp / doumbek) | 1/4" or XLR | ON only if direct passive gtr | **OFF** | `LIVE` | ON | Toggle per jam | Dial to taste |
| **Mac Mini USB** | **3rd Dedicated Command Mic** (isolated USB mic / 1-ch USB interface — *never through Model 12!*) | Direct USB to Mac Mini | N/A | **OFF** | Browser/Bridge `PTT` & `Hands-Free` | **NEVER monitor** | N/A | N/A |
| **Ch 3** | **Electric Bass** | 1/4" TS | ON (passive) | **OFF** | `LIVE` | ON | Toggle per jam | Dial to taste |
| **Ch 4** | **Korg minilogue** (mono) | 1/4" TS | OFF | **OFF** | `LIVE` | ON | Toggle per jam | Dial to taste |
| **Ch 5** | **Casio ToneBank** (CT-6xx mono) | 1/4" TS | OFF | **OFF** | `LIVE` | ON | Toggle per jam | Dial to taste |
| **Ch 6** | **Global Pedal FX Return** *(replaces Line 6 POD!)* | 1/4" TS | **OFF** | **OFF** | `LIVE` | **ON** | Optional (prints wet FX to looper!) | **`0` / `-∞` (MANDATORY!)** |
| **Ch 7/8** | **Roland FA-08 L/R** (Keys, Sequencer, Drums) | Dual 1/4" TS | N/A | **OFF** | `LIVE` | ON | Toggle per jam | Dial to taste |
| **Ch 9/10** | **BOSS RC-500 Return L/R** | Dual 1/4" TS | N/A | **OFF** | `LIVE` | **ON** | **OFF (MANDATORY!)** | Optional (see Rule #3 below!) |

### Should You Use the Line 6 POD?
- **Short answer: Leave it off the mixer (`Ch 6` is 10x more valuable as your Global Pedal FX Return or a dedicated 2nd SM57 mic for the Meinl doumbek / guitar amp).**
- **The ONLY case where the POD earns a spot:** If you run electric guitar + overdrive/distortion pedals **direct into `Ch 2`** with **no real guitar amp** and **Ableton turned off**, raw drive pedals into flat PA speakers sound fizzy without cabinet simulation. Even then, don't burn a mixer channel — put the POD inline at the very end of `Ch 2`'s guitar chain strictly as a clean amp/cab simulator, or just mic a real guitar amp with an **SM57** / use Ableton's Amp & Cabinet devices.

---

## 2. How to Wire the Global External Pedal FX Chain (`AUX 1 → Pedals → Ch 6`)

### Why `AUX 1` Instead of `AUX 2`? (Verified: Model 12 Manual p. 25 & p. 57)
- Plugging any cable into the rear **`AUX OUTPUT 2`** jack **completely disables the Model 12's internal digital FX processor** (manual p. 25: *"When the AUX OUTPUT AUX 2 jack is in use, the built-in effects cannot be used"*).
- Using **`AUX OUTPUT 1`** for your external guitar pedals gives you **both** your physical pedal FX bus (`AUX 1` orange knob) **and** the Model 12's onboard Reverb/Chorus/Delay (`AUX 2/FX` knob) simultaneously!
- **One-time menu setting (manual p. 57):** Open `MENU → MIXER → AUX1 SEND` and change `PRE FADER` → **`POST FADER`** (front-panel `POST` LED lights up). Now when you pull a channel's white fader down, its send to the pedals fades down naturally with it!

### Cabling, Levels & "100% Wet" Pedal Tip
1. **Cable:** Rear `AUX OUTPUT 1` (1/4" TS unbalanced cable — or via a passive Reamp box if vintage fuzz pedals get picky about impedance) → **First Global FX Pedal IN** → ... → **Last Pedal OUT** → Model 12 **`Ch 6` 1/4" LINE IN** (`INST` OFF).
2. **Gain staging (Line → Pedal level):** Mixer `AUX 1` outputs hotter line-level signal than a guitar pickup. Keep the **`AUX 1` Master knob around 9–10 o'clock** so synths don't clip analog delay/chorus chips, then bring `Ch 6` `GAIN` & fader up smoothly.
3. **Set global loop pedals as wet as possible:** Because your dry instrument is already heard on its own channel (`Ch 1–5`, `7/8`), set Mix/Blend knobs on global delay/reverb/mod pedals high (75–100% wet) so `Ch 6` acts as a pure wet FX fader!
4. **Bonus — `INSERT 1` & `INSERT 2` jacks (manual p. 25):** Channels `1` and `2` also have dedicated rear TRS `INSERT` jacks (`Tip = Send, Ring = Return`). Using a cheap TRS-to-dual-TS insert Y-cable lets you patch an "always-on" utility pedal (like the **MXR 6-Band EQ** or a compressor) exclusively onto `Ch 1` or `Ch 2` without touching the global `AUX 1` loop!

---

## 3. The 4 Anti-Feedback Rules (Looper + Global Pedals Together)

1. **Looper Rule (`Ch 9/10`):** **`Ch 9/10 SUB` switch = OFF (unpressed)**, and **`SUB Master MAIN` switch = OFF**.
2. **Pedal Bus Rule (`Ch 6`):** **`Ch 6 AUX 1` knob = `0` (fully counter-clockwise)**. *(Advanced dub trick: cracking `Ch 6 AUX 1` open 5–10% feeds a delay pedal back into itself for controlled dub echoes — keep a hand on the `Ch 6` `MUTE` button!)*
3. **Cross-Bus Figure-8 Rule (`Ch 9/10 AUX 1` vs `Ch 6 SUB`):**
   - **Mode A — Record wet pedals INTO the RC-500 looper:** Press **`Ch 6 SUB = ON`**, and keep **`Ch 9/10 AUX 1 = 0`**.
   - **Mode B — Run an existing RC-500 loop THROUGH the live pedals:** Keep **`Ch 6 SUB = OFF`**, and turn **`Ch 9/10 AUX 1` UP**.
   - **NEVER turn up `Ch 9/10 AUX 1` while `Ch 6 SUB` is ON** — that creates a figure-8 loop (`RC-500 → Ch 9/10 → AUX 1 → Pedals → Ch 6 → SUB → RC-500`)!
4. **No Dry Doubling on RC-500:** Either unpress `MAIN` on channels currently routed to `SUB`, or test `SETUP → INPUT → INST IN = OFF` on the RC-500 for loop-only return on `Ch 9/10`.

---

## 4. MIDI Star Topology (Clock Master: Ableton Live on M1 Mac Mini)

Connect USB-MIDI gear into a powered USB hub on the M1 Mac Mini *(note: TASCAM recommends plugging the Model 12's own USB-C audio cable **directly** into a Mac Mini port rather than through a hub — manual p. 25!)*:

| MIDI Ch | Device | Connection | Clock & Key Settings |
|---:|---|---|---|
| **Ch 1, 2** | **Roland FA-08** (Parts 1–2) | USB-MIDI (`USB Driver = GENERIC`) | `Sync Mode = SLAVE`, `Clock Source = USB`, `Sync Output = OFF`; turn `MIDI Rx = OFF` on Parts `3, 4, 14` |
| **Ch 3** | **Korg minilogue** | USB-MIDI | `Clock Source = Auto (USB)`, `Enable Tx/Rx MIDI = ON` |
| **Ch 4** | **Casio ToneBank** (CT-6xx) | 5-pin DIN from Model 12 `MIDI OUT` | `Chord/MIDI = MIDI` (set basic channel via pads `1–4`); check rear tuning (`A4 = 442 Hz` on CT-660!) |
| **Ch 10** | **Roland FA-08** (Part 10 Drums) | USB-MIDI | Primary SuperNATURAL / PCM drum engine |
| **Ch 14** | **BOSS RC-500** (`RX CTL CH`) | USB-MIDI | `SYNC CLOCK = USB`, `CLOCK OUT = OFF`, `OMNI = OFF`, `ASSIGN 1–8` = `CC 80–87` |
| **MCU** | **TASCAM Model 12** | Direct USB-C to Mac Mini | Mackie Control DAW faders/transport; `MIDI CLOCK/SPP = OFF` |
