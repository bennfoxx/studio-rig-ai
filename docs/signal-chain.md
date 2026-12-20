# Universal Signal Chain (Audio + MIDI + USB)

Builds directly on the baseline diagram (`docs/diagrams/current-signal-chain.svg`) and adds complete MIDI clock/control wiring so the **M1 Mac Mini running Ableton Live** acts as the central clock, recorder, and automation brain while keeping the **TASCAM Model 12 + BOSS RC-500** playable **even with the computer turned off**.

## 1. Audio Signal Flow

```mermaid
flowchart LR
    subgraph Sources["Instruments & Mics"]
        C1["Ch 1: Mic (XLR)"]
        C2["Ch 2: Guitar Pedalboard"]
        C3["Ch 3: Bass (INST)"]
        C4["Ch 4: Korg minilogue (mono)"]
        C5["Ch 5: Casio ToneBank (mono)"]
        C6["Ch 6: Line 6 POD (mono)"]
        C78["Ch 7/8: Roland FA-08 (L/R)"]
    end

    M12["TASCAM Model 12<br/>MAIN + SUB Buses<br/>24-bit / 48 kHz USB"]
    RC["BOSS RC-500<br/>Global Stereo Looper"]
    MAC["M1 Mac Mini<br/>Ableton Live (12-in / 10-out)"]
    OUT["Monitors & Headphones<br/>(MAIN OUT / PHONES 1–2)"]

    C1 & C2 & C3 & C4 & C5 & C6 & C78 --> M12
    M12 -->|"SUB OUT L/R"| RC
    RC -->|"Ch 9/10 (SUB button OFF!)"| M12
    M12 <-->|"USB-C (12-in / 10-out)"| MAC
    M12 --> OUT
```

### Channel Strip Settings Checklist

| Model 12 Ch | Source | `INST` | `+48V` | `MODE` | `MAIN` | `SUB` | Notes |
|---|---|---|---|---|---|---|---|
| **Ch 1** | Mic | OFF | Only if condenser | `LIVE` | ON | Toggle per jam | Voice commands can also tap this or a cheap USB desk mic |
| **Ch 2** | Pedalboard | ON (if direct hi-Z) | OFF | `LIVE` | ON | Toggle per jam | Confirm if pedalboard ends with amp/cab sim (line level → `INST` OFF) |
| **Ch 3** | Bass | ON (passive) | OFF | `LIVE` | ON | Toggle per jam | Check `GAIN` + green `SIG` LED (avoid red `PK`) |
| **Ch 4** | Korg minilogue | OFF | OFF | `LIVE` | ON | Toggle per jam | Mono 1/4" TS line |
| **Ch 5** | Casio ToneBank | OFF | OFF | `LIVE` | ON | Toggle per jam | Check rear tuning knob (default `A4 = 442 Hz`!) |
| **Ch 6** | Line 6 POD | OFF | OFF | `LIVE` | ON | Toggle per jam | Verify exact POD model |
| **Ch 7/8** | Roland FA-08 L/R | N/A | OFF | `LIVE` | ON | Toggle per jam | Stereo pair — primary drums + workstation keys |
| **Ch 9/10** | BOSS RC-500 L/R | N/A | OFF | `LIVE` | **ON** | **OFF (MANDATORY)** | **Loop return — never press `SUB` here!** |

### Anti-Feedback & No-Doubling Rules (`SUB → RC-500 → Ch 9/10`)

1. **Ch 9/10 `SUB` switch = OFF (unpressed)** — prevents infinite RC-500 feedback howl.
2. **SUB Master strip `MAIN` switch = OFF (unpressed)** — stops the `SUB` bus from doubling directly into `MAIN MIX L/R` alongside `Ch 9/10` (Model 12 manual p. 24).
3. **Avoid dry doubling:** On the RC-500 (`SETUP → INPUT → INST IN`), `OUT-A&B` passes live dry audio through. Either:
   - Keep `MAIN` **OFF** on whichever channel you are currently sending to `SUB` (so you hear it once via Ch 9/10), **or**
   - Test `INST IN = OFF` on the RC-500 if you want dry monitoring on Ch 1–8 and loop-only playback on Ch 9/10.
4. **USB Send Point:** `MENU → MIXER → MTR/USB SEND POINT` → **`PRE COMP`** (cleanest raw multitracks into Ableton; press `F4` to apply to all channels).

## 2. MIDI Star Topology (Clock Master: Ableton Live)

Use **USB-MIDI into a powered USB hub on the M1 Mac Mini** for every device that has native USB-MIDI — zero daisy-chain latency, zero adapter mess, and every device shows up independently in **Web MIDI** and **Ableton Live**:

```mermaid
flowchart TB
    MAC["M1 Mac Mini<br/>Ableton Live = MASTER CLOCK<br/>(MIDI Sync OUT = ON)"]
    HUB["Powered USB Hub"]
    M12["TASCAM Model 12<br/>MCU / DAW Control + 5-pin DIN OUT/IN"]
    FA["Roland FA-08<br/>USB Driver = GENERIC<br/>Sync = SLAVE (USB)<br/>Parts: Ch 1, 2, 10 (Drums)"]
    RC["BOSS RC-500<br/>Sync = USB, Clock Out = OFF<br/>RX CTL CH = 14<br/>RX NOTE CH = 10"]
    KL["Korg minilogue<br/>Clock = Auto (USB)<br/>MIDI Ch = 3"]
    CS["Casio ToneBank<br/>5-pin DIN (via Model 12 MIDI OUT<br/>or USB-MIDI DIN cable)<br/>MIDI Ch = 4"]

    MAC <--> HUB
    HUB <-->|"USB"| M12
    HUB <-->|"USB"| FA
    HUB <-->|"USB"| RC
    HUB <-->|"USB"| KL
    M12 -.->|"5-pin DIN MIDI OUT"| CS
```

### Universal MIDI Channel Plan (Zero Collisions)

| MIDI Ch | Device | Role | Clock Setting |
|---:|---|---|---|
| **Ch 1** | Roland FA-08 (Part 1) | Main piano / EP / keys | `Sync Mode = SLAVE`, `Clock Source = USB`, `Sync Output = OFF` |
| **Ch 2** | Roland FA-08 (Part 2) | Layered synth / pad / strings | Same Studio Set |
| **Ch 3** | Korg minilogue | Analog poly synth + CC automation | `Clock Source = Auto (USB)`, `Tx/Rx MIDI = ON` |
| **Ch 4** | Casio ToneBank | Vintage PCM keys / lo-fi textures | `Chord/MIDI = MIDI` (set via pads 1–4) |
| **Ch 10** | Roland FA-08 (Part 10) *or* RC-500 Rhythm | Drums (keep one muted/unassigned if both active!) | Sync'd to Ableton |
| **Ch 14** | BOSS RC-500 (`RX CTL CH`) | Looper CC control (`ASSIGN 1–8`) & Memory PC | `SYNC CLOCK = USB`, `CLOCK OUT = OFF`, `OMNI = OFF` |
| **Ch 15–16** | Reserved (e.g., Line 6 POD / future pedals) | Program changes / tap tempo / FX | — |
| **MCU** | TASCAM Model 12 DAW Control | Faders, Mute, Solo, Rec Arm, Transport | Not a musical note channel |

> **Important FA-08 Tip:** Inside your template **Studio Set** (`USER 001`), turn **`MIDI Rx = OFF`** on Parts **3, 4, and 14** so notes/CCs meant for the minilogue, Casio, or RC-500 never trigger the FA-08.
