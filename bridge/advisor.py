"""Non-personified studio reference retriever and OpenClaw/Gemini Helium advisor.

Grounds responses against `web/data/manuals-index.json`, `web/data/troubleshooting.json`,
and `web/data/midi-specs.json`. Supports four passive technical modes:
`search`, `troubleshoot`, `experiment`, and `feedback`.
"""

from __future__ import annotations

from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
from typing import Any
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "web" / "data"
DEFAULT_OPENCLAW_CONFIG = Path.home() / ".openclaw" / "openclaw.json"
DEFAULT_GATEWAY_URL = "http://127.0.0.1:18789"
DEFAULT_AGENT_ID = "studio-rig"
DEFAULT_MODEL = "google/gemini-4-helium"
VALID_MODES = ("search", "troubleshoot", "experiment", "feedback")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "get", "how", "i", "if", "in", "into", "is", "it", "its",
    "me", "my", "no", "not", "of", "on", "or", "our", "should", "so", "that",
    "the", "their", "then", "there", "this", "to", "use", "using", "via",
    "what", "when", "where", "which", "who", "why", "will", "with", "would",
    "you", "your",
})

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[/-][a-z0-9]+)*|\+48v")
_GREETING_PREFIX_RE = re.compile(
    r"^(?:\s*(?:sure|certainly|absolutely|of course|hello|hi|hey|greetings|"
    r"happy to help|glad to help|great question|no problem)[!.,:\s-]+)+",
    re.IGNORECASE,
)

# Cached data store keyed by resolved data directory path.
_CACHE: dict[str, dict[str, Any]] = {}

SYSTEM_PROMPT = (
    "Passive technical studio reference engine. "
    "Output contract: impersonal, clinical engineering tone only. "
    "Use concise bullet points, ordered diagnostic steps, or Markdown tables. "
    "Strictly prohibited: persona/character/GM roleplay, names, first-person pronouns (I, me, my), "
    "greetings, sign-offs, compliments, apologies, or conversational filler. "
    "Cite retrieved manual facts inline as [<Device Label> · <doc> · p. <page>]. "
    "Report only verified values from the supplied manual context, MIDI specs, troubleshooting entries, "
    "and safety invariants. Flag unverified hardware details explicitly. "
    "Lead with triggered hardware safety invariants before routing, patch, or MIDI steps."
)

_MODE_DIRECTIVES: dict[str, str] = {
    "search": (
        "Mode: search. Provide a concise factual answer with exact parameter names, MIDI channels/CCs, "
        "jack labels, and inline document/page citations."
    ),
    "troubleshoot": (
        "Mode: troubleshoot. Output ordered diagnostic steps starting with hardware safety/feedback isolation, "
        "then physical cabling, hardware menu settings, and DAW/OS configuration."
    ),
    "experiment": (
        "Mode: experiment. Output one or more loop-safe patch configurations covering Goal, Signal/MIDI Path, "
        "Controls/CC values, and explicit level/feedback Safeguards."
    ),
    "feedback": (
        "Mode: feedback. Audit the proposed setup for gain, impedance, phantom power, cross-bus Figure-8 feedback, "
        "internal FX disable, dry doubling, MIDI clock conflicts, and tuning mismatches."
    ),
}

# Hardware safety invariants paired with trigger regexes.
_SAFETY_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\baux\s*2\b|\baux\s+output\s*2\b|\binternal\s+(?:fx|effects?|reverb|delay)\b|\bbuilt[-\s]?in\s+effects?\b", re.I),
        "SAFETY [TASCAM Model 12 · model-12_owners_manual_vh4 · p. 25]: Never plug into rear AUX OUTPUT 2 when using onboard FX — any cable in AUX OUTPUT 2 disables the Model 12 internal digital FX processor. Route external pedals via AUX OUTPUT 1 (POST FADER, p. 57) -> Ch 6.",
    ),
    (
        re.compile(r"\bfigure[-\s]?8\b|\bcross[-\s]?bus\b|\bch\s*9/10\b|\bch\s*6\b|\brc[-\s]?500\b|\blooper\b|\bfeedback\b|\bhowl\b|\boscillat", re.I),
        "SAFETY [Cross-Bus Figure-8 Rule · TASCAM Model 12 pp. 24–25, 57 · BOSS RC-500 p. 14]: Keep Ch 9/10 SUB = OFF, SUB Master MAIN = OFF, and Ch 6 AUX 1 = 0. Never set Ch 9/10 AUX 1 > 0 while Ch 6 SUB = ON (creates RC-500 -> Ch 9/10 -> AUX 1 -> Pedals -> Ch 6 -> SUB -> RC-500 feedback loop).",
    ),
    (
        re.compile(r"\bphantom\b|\+48\s*v?\b|\b48\s*v\b|\bsm[-\s]?58\b|\bsm[-\s]?57\b|\bdynamic\s+mic|\bmicrophone\b|\bmic\b|\bdoumbek\b|\bvoice\s+command", re.I),
        "SAFETY [TASCAM Model 12 pp. 22, 56 · Shure SM58/SM57 Guides]: Keep PHANTOM +48V = OFF globally on Model 12 (applies +48V across all XLRs 1–10 simultaneously) and BOSS RC-500. Use Model 12 GAIN BOOST (+6/+12 dB) for extra dynamic mic trim; isolate any dedicated 3rd voice-command mic directly on the M1 Mac Mini (never routed to Model 12/speakers, autoGainControl=false).",
    ),
    (
        re.compile(r"\bpedal\b|\baux\s*1\b|\baux\s+output\s*1\b|\bpost\s+fader\b|\breamp\b|\bline\s+level\b|\bpod\b|\binsert\b", re.I),
        "SAFETY [TASCAM Model 12 pp. 25, 57]: Configure MENU -> MIXER -> AUX1 SEND -> POST FADER, keep AUX 1 Master near 9–10 o'clock for line-to-pedal headroom, set global pedal Mix to 75–100% wet, set Ch 6 INST = OFF and Ch 6 AUX 1 = 0, and leave Line 6 POD off the mixer.",
    ),
    (
        re.compile(r"\bdouble\s+dry\b|\bdoubling\b|\bcomb[-\s]?filter|\bphasey\b|\binst\s+in\b|\bsub\s+(?:out|bus|master|button|switch)\b", re.I),
        "SAFETY [BOSS RC-500 p. 14 · TASCAM Model 12 p. 24]: Keep SUB Master MAIN = OFF. To avoid dry doubling on Ch 9/10, unpress MAIN on channels sent to SUB or set RC-500 SETUP -> INPUT -> INST IN = OFF; set Ableton Input Monitoring = OFF on tracks monitored live via Model 12 MAIN.",
    ),
    (
        re.compile(r"\bcasio\b|\bct[-\s]?6(?:50|55|60|xx)\b|\btonebank\b|\b442\b|\btun(?:e|ing|ed)\b|\bsharp\b", re.I),
        "NOTE [Casio CT-660 Owner's Manual · p. 27]: Factory tuning center is A4 = 442 Hz (±30 cents), not 440 Hz. Adjust the rear Tuning knob downward against a 440 Hz reference tuner.",
    ),
    (
        re.compile(r"\bclock\b|\bsync\b|\bdrift\b|\btempo\b|\bmidi\s+loop\b|\bstuck\s+notes?\b|\blocal\s+(?:control|switch)\b|\busb\s+hub\b", re.I),
        "INVARIANT [MIDI Star Topology · Ableton Master @ 48 kHz]: Enable Sync on Ableton MIDI Output ports only. Connect Model 12 USB-C directly to the M1 Mac Mini (no hub, p. 25); set FA-08 USB Driver = GENERIC, Sync = SLAVE/USB, mute Rx on Parts 3/4/14; set minilogue Clock = Auto (USB); set RC-500 RX CTL CH = 14, SYNC CLOCK = USB, CLOCK OUT = OFF, OMNI = OFF.",
    ),
)

_DEVICE_HINTS: dict[str, tuple[str, ...]] = {
    "tascam-model-12": ("tascam", "model 12", "model-12", "aux 1", "aux 2", "sub", "ch 6", "ch 9/10", "mcu", "fader", "insert", "gain boost"),
    "boss-rc-500": ("boss", "rc-500", "rc500", "looper", "loop station", "rx ctl", "assign", "inst in"),
    "roland-fa-08": ("roland", "fa-08", "fa08", "supernatural", "studio set", "generic"),
    "korg-minilogue": ("korg", "minilogue", "cutoff", "resonance", "vco", "eg", "lfo", "motion"),
    "casio-tonebank": ("casio", "tonebank", "ct-650", "ct-655", "ct-660", "ct660", "442"),
    "shure-mics": ("shure", "sm58", "sm57", "sm-58", "sm-57", "doumbek", "dynamic mic", "phantom", "48v"),
    "ableton-live": ("ableton", "abletonosc", "live", "daw", "drum rack", "osc", "48 khz"),
}


def _tokenize(text: str) -> list[str]:
    """Tokenize text while preserving compound hardware identifiers (e.g., 9/10, rc-500, +48v)."""
    raw_tokens = _TOKEN_RE.findall(text.lower())
    tokens: list[str] = []
    for tok in raw_tokens:
        if tok in _STOPWORDS:
            continue
        if len(tok) == 1 and not tok.isdigit():
            continue
        tokens.append(tok)
        # Also emit split sub-tokens for hyphenated/slashed tokens so "rc500"/"rc"/"500" match.
        if "-" in tok or "/" in tok:
            parts = [p for p in re.split(r"[/-]", tok) if p and p not in _STOPWORDS]
            for part in parts:
                if len(part) > 1 or part.isdigit():
                    tokens.append(part)
            collapsed = tok.replace("-", "").replace("/", "")
            if collapsed != tok:
                tokens.append(collapsed)
    return tokens


def _unique_query_terms(query: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for tok in _tokenize(query):
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _clean_snippet(text: str, query_terms: list[str], max_len: int = 320) -> str:
    """Extract the most relevant single-line snippet from a chunk."""
    flat = re.sub(r"\s+", " ", text or "").strip()
    if len(flat) <= max_len:
        return flat
    lower = flat.lower()
    best_pos = 0
    for term in query_terms:
        pos = lower.find(term)
        if pos != -1:
            best_pos = max(0, pos - 70)
            break
    snippet = flat[best_pos: best_pos + max_len].strip()
    if best_pos > 0:
        snippet = "..." + snippet
    if best_pos + max_len < len(flat):
        snippet = snippet + "..."
    return snippet


def _load_data(data_dir: Path | None = None) -> dict[str, Any]:
    """Load and cache JSON knowledge files plus precomputed BM25 statistics."""
    resolved = (data_dir or DATA_DIR).resolve()
    key = str(resolved)
    if key in _CACHE:
        return _CACHE[key]

    manuals_raw = json.loads((resolved / "manuals-index.json").read_text(encoding="utf-8"))
    troubleshooting_raw = json.loads((resolved / "troubleshooting.json").read_text(encoding="utf-8"))
    midi_raw = json.loads((resolved / "midi-specs.json").read_text(encoding="utf-8"))

    chunks: list[dict[str, Any]] = list(manuals_raw.get("chunks", []))
    doc_freq: Counter[str] = Counter()
    chunk_tf: list[Counter[str]] = []
    heading_tokens: list[set[str]] = []
    doc_lengths: list[int] = []

    for chunk in chunks:
        heading = str(chunk.get("heading", ""))
        body = str(chunk.get("text", ""))
        dev_label = str(chunk.get("device_label", ""))
        doc_name = str(chunk.get("doc", ""))
        h_toks = _tokenize(f"{dev_label} {heading} {doc_name}")
        b_toks = _tokenize(body)
        combined = h_toks + b_toks
        tf = Counter(combined)
        chunk_tf.append(tf)
        heading_tokens.append(set(h_toks))
        doc_lengths.append(max(1, len(combined)))
        for term in tf:
            doc_freq[term] += 1

    n_docs = max(1, len(chunks))
    avgdl = sum(doc_lengths) / n_docs
    idf: dict[str, float] = {
        term: math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
        for term, df in doc_freq.items()
    }

    store = {
        "devices": manuals_raw.get("devices", {}),
        "chunks": chunks,
        "chunk_tf": chunk_tf,
        "heading_tokens": heading_tokens,
        "doc_lengths": doc_lengths,
        "avgdl": avgdl,
        "idf": idf,
        "scenarios": list(troubleshooting_raw.get("scenarios", [])),
        "midi_specs": midi_raw,
        "midi_devices": list(midi_raw.get("devices", [])),
    }
    _CACHE[key] = store
    return store


def detect_safety_warnings(query: str, chunks: list[dict[str, Any]] | None = None) -> list[str]:
    """Return deduplicated verified hardware safety invariants triggered by the query/context."""
    haystack = query
    # Include top heading/device context lightly only for high-signal terms to avoid noisy alerts.
    if chunks:
        top_text = " ".join(f"{c.get('heading', '')}" for c in chunks[:2])
        if re.search(r"\baux\s*2\b|\bfigure[-\s]?8\b|\bphantom\b|\+48v\b|\b442\b", top_text, re.I):
            haystack = f"{query} {top_text}"

    warnings: list[str] = []
    for pattern, message in _SAFETY_RULES:
        if pattern.search(haystack) and message not in warnings:
            warnings.append(message)
    return warnings


def _infer_device_boosts(query_lower: str) -> set[str]:
    boosted: set[str] = set()
    for dev_id, hints in _DEVICE_HINTS.items():
        if any(h in query_lower for h in hints):
            boosted.add(dev_id)
    return boosted


def retrieve_manual_context(
    query: str,
    device: str | None = None,
    top_k: int = 6,
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Retrieve BM25-ranked manual chunks, troubleshooting entries, MIDI specs, and safety warnings."""
    store = _load_data(data_dir)
    q_clean = (query or "").strip()
    q_lower = q_clean.lower()
    q_terms = _unique_query_terms(q_clean)
    device_filter = device.strip().lower() if device else None
    boosted_devices = _infer_device_boosts(q_lower)

    # Extract meaningful bigrams for exact phrase boosting.
    raw_words = re.findall(r"[a-z0-9/+.-]+", q_lower)
    phrases = [
        f"{raw_words[i]} {raw_words[i + 1]}"
        for i in range(len(raw_words) - 1)
        if len(raw_words[i]) > 1 or raw_words[i].isdigit()
    ]
    if re.search(r"aux\s*2", q_lower):
        phrases.extend(["aux output 2", "aux 2"])
    if re.search(r"filter\s+cutoff", q_lower):
        phrases.append("filter cutoff")
    if re.search(r"\b442\b", q_lower):
        phrases.extend(["442 hz", "a4 = 442"])

    k1 = 1.5
    b = 0.75
    avgdl = store["avgdl"]
    idf = store["idf"]

    scored_chunks: list[tuple[float, dict[str, Any]]] = []
    for idx, chunk in enumerate(store["chunks"]):
        if device_filter and str(chunk.get("device", "")).lower() != device_filter:
            continue
        tf: Counter[str] = store["chunk_tf"][idx]
        if not q_terms:
            continue

        dl = store["doc_lengths"][idx]
        score = 0.0
        matched_terms = 0
        h_set: set[str] = store["heading_tokens"][idx]
        for term in q_terms:
            freq = tf.get(term, 0)
            if freq <= 0:
                continue
            matched_terms += 1
            term_idf = idf.get(term, 0.5)
            denom = freq + k1 * (1.0 - b + b * dl / avgdl)
            score += term_idf * (freq * (k1 + 1.0)) / denom
            if term in h_set:
                score += term_idf * 0.9

        if matched_terms == 0:
            continue

        # Coverage ratio bonus rewards chunks matching multiple query concepts.
        coverage = matched_terms / max(1, len(q_terms))
        score += coverage * 2.5

        combined_lower = (str(chunk.get("heading", "")) + " " + str(chunk.get("text", ""))).lower()
        for phrase in phrases:
            if phrase and phrase in combined_lower:
                score += 1.6

        if str(chunk.get("doc", "")) == "quick-reference":
            score *= 1.35

        if str(chunk.get("device", "")) in boosted_devices:
            score *= 1.2

        # Targeted signal boosts for exact high-risk facts.
        if ("aux 2" in q_lower or "aux output 2" in q_lower) and "built-in effects" in combined_lower:
            score += 4.5
        if "442" in q_lower and "442" in combined_lower:
            score += 4.0
        if "cutoff" in q_lower and ("43" in combined_lower or "cc 43" in combined_lower):
            score += 3.0
        if ("phantom" in q_lower or "48v" in q_lower) and "+48v" in combined_lower:
            score += 2.5

        scored_chunks.append((score, chunk))

    scored_chunks.sort(key=lambda item: item[0], reverse=True)
    top_chunks: list[dict[str, Any]] = []
    for score, chunk in scored_chunks[: max(1, top_k)]:
        top_chunks.append({
            "id": str(chunk.get("id", "")),
            "device": str(chunk.get("device", "")),
            "device_label": str(chunk.get("device_label", "")),
            "doc": str(chunk.get("doc", "")),
            "page": int(chunk.get("page", 1)),
            "heading": str(chunk.get("heading", "")),
            "text": str(chunk.get("text", "")),
            "snippet": _clean_snippet(str(chunk.get("text", "")), q_terms),
            "score": round(score, 3),
        })

    # Score troubleshooting scenarios.
    scored_scenarios: list[tuple[float, dict[str, Any]]] = []
    for sc in store["scenarios"]:
        blob = " ".join([
            str(sc.get("id", "")),
            str(sc.get("title", "")),
            str(sc.get("symptom", "")),
            " ".join(str(s) for s in sc.get("steps", [])),
            str(sc.get("ref", "")),
        ]).lower()
        hits = sum(1 for t in q_terms if t in blob)
        if hits > 0:
            bonus = 1.5 if any(p in blob for p in phrases) else 0.0
            if sc.get("severity") == "critical" and any(k in q_lower for k in ("feedback", "9/10", "rc-500", "rc500", "ch 6", "sub")):
                bonus += 2.0
            scored_scenarios.append((hits + bonus, sc))
    scored_scenarios.sort(key=lambda item: item[0], reverse=True)
    matched_troubleshooting = [sc for _, sc in scored_scenarios[:3]]

    # Score MIDI devices and matching CCs.
    scored_midi: list[tuple[float, dict[str, Any]]] = []
    for dev in store["midi_devices"]:
        dev_id = str(dev.get("id", ""))
        if device_filter and dev_id.lower() != device_filter:
            continue
        blob_parts = [
            dev_id,
            str(dev.get("name", "")),
            str(dev.get("role", "")),
            str(dev.get("audio_channel", "")),
            str(dev.get("midi_connection", "")),
            str(dev.get("clock_setting", "")),
        ]
        for ctrl in dev.get("controls", []):
            blob_parts.append(f"{ctrl.get('label', '')} {ctrl.get('detail', '')}")
        for cc in dev.get("quick_ccs", []):
            blob_parts.append(f"cc {cc.get('cc', '')} {cc.get('name', '')}")
        blob = " ".join(blob_parts).lower()

        hits = sum(1 for t in q_terms if t in blob)
        cc_hits = [
            cc for cc in dev.get("quick_ccs", [])
            if any(t in f"cc {cc.get('cc', '')} {cc.get('name', '')}".lower() for t in q_terms)
        ]
        if hits > 0 or cc_hits or dev_id in boosted_devices:
            score = hits + (2.0 * len(cc_hits)) + (2.0 if dev_id in boosted_devices else 0.0)
            entry = dict(dev)
            if cc_hits:
                entry["matched_ccs"] = cc_hits
            scored_midi.append((score, entry))
    scored_midi.sort(key=lambda item: item[0], reverse=True)
    matched_midi = [dev for _, dev in scored_midi[:3]]

    safety_warnings = detect_safety_warnings(q_clean, top_chunks)

    return {
        "chunks": top_chunks,
        "troubleshooting": matched_troubleshooting,
        "midi_devices": matched_midi,
        "safety_warnings": safety_warnings,
    }


def _strip_conversational_prefix(text: str) -> str:
    """Remove accidental leading greetings/filler without altering technical body."""
    cleaned = (text or "").strip()
    cleaned = _GREETING_PREFIX_RE.sub("", cleaned).strip()
    return cleaned


def _format_citations(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": str(c.get("id", "")),
            "device_label": str(c.get("device_label", "")),
            "doc": str(c.get("doc", "")),
            "page": int(c.get("page", 1)),
            "heading": str(c.get("heading", "")),
            "snippet": str(c.get("snippet", "")),
        }
        for c in chunks
    ]


def _build_grounded_prompt(query: str, mode: str, context: dict[str, Any]) -> str:
    lines: list[str] = [
        SYSTEM_PROMPT,
        _MODE_DIRECTIVES.get(mode, _MODE_DIRECTIVES["search"]),
        "",
        f"QUERY: {query.strip()}",
    ]

    if context["safety_warnings"]:
        lines.append("\nSAFETY INVARIANTS:")
        for w in context["safety_warnings"]:
            lines.append(f"- {w}")

    if context["midi_devices"]:
        lines.append("\nRELEVANT MIDI SPECS:")
        for dev in context["midi_devices"]:
            chs = dev.get("midi_channels", [])
            lines.append(
                f"- {dev.get('name')} | Audio: {dev.get('audio_channel')} | "
                f"MIDI Ch: {chs} | Clock: {dev.get('clock_setting')}"
            )
            for cc in dev.get("matched_ccs", [])[:6]:
                lines.append(f"  - CC {cc.get('cc')}: {cc.get('name')} (default {cc.get('default')})")

    if context["troubleshooting"]:
        lines.append("\nMATCHING TROUBLESHOOTING:")
        for sc in context["troubleshooting"][:2]:
            lines.append(f"- [{sc.get('severity', 'info').upper()}] {sc.get('title')} ({sc.get('ref')})")
            for step in sc.get("steps", [])[:4]:
                lines.append(f"  - {step}")

    if context["chunks"]:
        lines.append("\nMANUAL EXCERPTS:")
        for c in context["chunks"][:6]:
            cite = f"[{c['device_label']} · {c['doc']} · p. {c['page']}]"
            lines.append(f"- {cite} {c['heading']}: {c['snippet']}")

    lines.append("\nRespond strictly following the output contract above.")
    return "\n".join(lines)


def _synthesize_local_answer(query: str, mode: str, context: dict[str, Any]) -> str:
    """Deterministic offline technical markdown synthesis with zero personification."""
    sections: list[str] = []

    if context["safety_warnings"]:
        sections.append("### Safety & Routing Invariants")
        sections.extend(f"- {w}" for w in context["safety_warnings"])

    if mode == "troubleshoot" and context["troubleshooting"]:
        sections.append("### Diagnostic Sequence")
        step_num = 1
        for sc in context["troubleshooting"][:2]:
            sections.append(f"**{sc.get('title')}** (`{sc.get('severity', 'info')}`) — {sc.get('ref', '')}")
            for step in sc.get("steps", []):
                sections.append(f"{step_num}. {step}")
                step_num += 1
    elif mode == "experiment":
        sections.append("### Loop-Safe Patch Parameters")
        if context["midi_devices"]:
            for dev in context["midi_devices"][:2]:
                sections.append(
                    f"- **{dev.get('name')}** — Audio: `{dev.get('audio_channel')}` · "
                    f"MIDI Ch: `{dev.get('midi_channels')}` · Clock: `{dev.get('clock_setting')}`"
                )
                for cc in dev.get("matched_ccs", [])[:6]:
                    sections.append(f"  - `CC {cc.get('cc')}`: {cc.get('name')} (default `{cc.get('default')}`)")
        sections.append("- **Safeguard:** Keep `PHANTOM +48V = OFF`, `Ch 9/10 SUB = OFF`, `SUB Master MAIN = OFF`, and `Ch 6 AUX 1 = 0`. Never pair `Ch 9/10 AUX 1 > 0` with `Ch 6 SUB = ON`.")
        sections.append("- **Leveling:** Set `AUX 1 SEND = POST FADER`, `AUX 1 Master ~9–10 o'clock`, global pedal Mix `75–100%` wet.")
    elif mode == "feedback":
        sections.append("### Technical Audit")
        sections.append("| Check | Status / Rule |")
        sections.append("|---|---|")
        sections.append("| Phantom Power | `PHANTOM +48V = OFF` globally on Model 12 (all XLRs 1–10) and RC-500 |")
        sections.append("| Internal FX Bus | Use `AUX OUTPUT 1` only (`AUX OUTPUT 2` disables onboard FX, p. 25) |")
        sections.append("| Feedback / Cross-Bus | `Ch 9/10 SUB = OFF`, `Ch 6 AUX 1 = 0`, never pair `Ch 9/10 AUX 1 > 0` + `Ch 6 SUB = ON` |")
        sections.append("| Clock Topology | Ableton Live master @ 48 kHz; `Sync` Out only; Model 12 direct USB-C |")
        if context["troubleshooting"]:
            sections.append("\n### Related Failure Modes")
            for sc in context["troubleshooting"][:2]:
                sections.append(f"- **{sc.get('title')}** (`{sc.get('severity')}`): {sc.get('symptom')}")

    if context["midi_devices"] and mode in ("search", "troubleshoot"):
        sections.append("### MIDI & Channel Reference")
        for dev in context["midi_devices"][:3]:
            line = (
                f"- **{dev.get('name')}**: Audio `{dev.get('audio_channel')}` · "
                f"MIDI `{dev.get('midi_connection')}` · Ch `{dev.get('midi_channels')}` · "
                f"Clock: `{dev.get('clock_setting')}`"
            )
            sections.append(line)
            matched_ccs = dev.get("matched_ccs") or []
            if matched_ccs:
                cc_str = ", ".join(f"`CC {cc['cc']}` {cc['name']}" for cc in matched_ccs[:8])
                sections.append(f"  - Matched CCs: {cc_str}")
            elif dev.get("quick_ccs") and re.search(r"\bcc\b|\bmidi\b|\bcutoff\b|\bassign\b", query, re.I):
                cc_str = ", ".join(f"`CC {cc['cc']}` {cc['name']}" for cc in dev["quick_ccs"][:6])
                sections.append(f"  - Key CCs: {cc_str}")

    if mode != "troubleshoot" and context["troubleshooting"]:
        top_sc = context["troubleshooting"][0]
        sections.append(f"### Troubleshooting: {top_sc.get('title')}")
        for idx, step in enumerate(top_sc.get("steps", [])[:4], start=1):
            sections.append(f"{idx}. {step}")

    if context["chunks"]:
        sections.append("### Manual References")
        for c in context["chunks"][:4]:
            cite = f"[{c['device_label']} · {c['doc']} · p. {c['page']}]"
            sections.append(f"- {cite} **{c['heading']}** — {c['snippet']}")

    if not sections:
        sections.append(f"No matching manual entries found for `{query}`.")

    return "\n".join(sections).strip()


def _read_gateway_token(config_path: Path | None = None) -> str | None:
    """Resolve OpenClaw gateway bearer token in memory without logging or printing."""
    env_token = os.environ.get("OPENCLAW_GATEWAY_TOKEN", "").strip()
    if env_token:
        return env_token
    cfg_path = config_path or DEFAULT_OPENCLAW_CONFIG
    if not cfg_path.exists():
        return None
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        auth = cfg.get("gateway", {}).get("auth", {}) if isinstance(cfg, dict) else {}
        tok = auth.get("token") if isinstance(auth, dict) else None
        return str(tok).strip() if tok else None
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def _extract_responses_text(data: dict[str, Any]) -> str:
    """Extract text content from OpenClaw `/v1/responses` or OpenAI-compatible JSON."""
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()
    output = data.get("output")
    if isinstance(output, list):
        parts: list[str] = []
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and isinstance(block.get("text"), str):
                        parts.append(block["text"])
            elif isinstance(item.get("text"), str):
                parts.append(item["text"])
        if parts:
            return "\n".join(p.strip() for p in parts if p.strip())
    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        content = msg.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
    return ""


def _http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: float,
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object response")
    return parsed


def _gateway_reachable(url: str, timeout: float = 1.2) -> bool:
    """Fast TCP probe so offline gateway fails over immediately."""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _call_openclaw_gateway(
    prompt: str,
    *,
    agent_id: str,
    model: str,
    gateway_url: str,
    token: str | None,
) -> str | None:
    if not _gateway_reachable(gateway_url, timeout=1.2):
        return None

    headers: dict[str, str] = {
        "x-openclaw-agent-id": agent_id,
        "x-openclaw-model": model,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    base = gateway_url.rstrip("/")
    # Primary: OpenClaw Responses API.
    responses_payload = {
        "model": f"openclaw/{agent_id}",
        "instructions": SYSTEM_PROMPT,
        "input": prompt,
    }
    try:
        data = _http_post_json(f"{base}/v1/responses", responses_payload, headers, timeout=25.0)
        text = _extract_responses_text(data)
        if text:
            return text
    except urllib.error.HTTPError as exc:
        if exc.code not in (404, 405, 501):
            return None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None

    # Fallback: OpenAI-compatible Chat Completions endpoint.
    chat_payload = {
        "model": f"openclaw/{agent_id}",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    try:
        data = _http_post_json(f"{base}/v1/chat/completions", chat_payload, headers, timeout=25.0)
        text = _extract_responses_text(data)
        return text or None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def _parse_openclaw_cli_json(stdout: str) -> str:
    """Extract assistant reply text from `openclaw agent --local --json` output."""
    text = (stdout or "").strip()
    if not text:
        return ""
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return ""

    if not isinstance(parsed, dict):
        return ""
    for key in ("reply", "text", "output", "message", "content"):
        val = parsed.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    payloads = parsed.get("payloads")
    if isinstance(payloads, list):
        parts = [
            str(p.get("text", "")).strip()
            for p in payloads
            if isinstance(p, dict) and str(p.get("text", "")).strip()
        ]
        if parts:
            return "\n".join(parts)
    result = parsed.get("result")
    if isinstance(result, dict):
        for key in ("text", "reply", "output"):
            val = result.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        r_payloads = result.get("payloads")
        if isinstance(r_payloads, list):
            parts = [
                str(p.get("text", "")).strip()
                for p in r_payloads
                if isinstance(p, dict) and str(p.get("text", "")).strip()
            ]
            if parts:
                return "\n".join(parts)
    return ""


def _call_openclaw_local_cli(prompt: str, *, agent_id: str, model: str) -> str | None:
    if os.environ.get("OPENCLAW_DISABLE_CLI") == "1":
        return None
    openclaw_bin = shutil.which("openclaw")
    if not openclaw_bin:
        return None

    candidate_agents = [agent_id] if agent_id == "main" else [agent_id, "main"]
    for candidate in candidate_agents:
        cmd = [
            openclaw_bin,
            "agent",
            "--local",
            "--agent",
            candidate,
            "--model",
            model,
            "--json",
            "-m",
            prompt,
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode == 0:
            reply = _parse_openclaw_cli_json(proc.stdout)
            if reply:
                return reply
    return None


def _call_gemini_api(prompt: str, *, model: str) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model_name = model.split("/", 1)[-1] if "/" in model else model
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    try:
        data = _http_post_json(url, payload, {}, timeout=20.0)
        candidates = data.get("candidates")
        if isinstance(candidates, list) and candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            texts = [str(p.get("text", "")).strip() for p in parts if isinstance(p, dict) and p.get("text")]
            if texts:
                return "\n".join(texts)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def ask_studio_expert(
    query: str,
    device: str | None = None,
    mode: str = "search",
    allow_llm: bool = True,
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Answer a studio routing, MIDI, troubleshooting, or recording query with grounded citations."""
    normalized_mode = (mode or "search").strip().lower()
    if normalized_mode not in VALID_MODES:
        normalized_mode = "search"

    context = retrieve_manual_context(query, device=device, top_k=6, data_dir=data_dir)
    citations = _format_citations(context["chunks"])
    agent_id = os.environ.get("OPENCLAW_AGENT_ID", DEFAULT_AGENT_ID).strip() or DEFAULT_AGENT_ID
    model = os.environ.get("OPENCLAW_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    gateway_url = os.environ.get("OPENCLAW_GATEWAY_URL", DEFAULT_GATEWAY_URL).strip() or DEFAULT_GATEWAY_URL

    provider = "local-manual-index"
    active_model = "deterministic-bm25"
    answer = ""

    if allow_llm:
        prompt = _build_grounded_prompt(query, normalized_mode, context)

        # 1. OpenClaw Gateway loopback HTTP API.
        token = _read_gateway_token()
        gw_reply = _call_openclaw_gateway(
            prompt,
            agent_id=agent_id,
            model=model,
            gateway_url=gateway_url,
            token=token,
        )
        if gw_reply:
            answer = _strip_conversational_prefix(gw_reply)
            provider = "openclaw-gateway"
            active_model = model

        # 2. Embedded OpenClaw CLI fallback.
        if not answer:
            cli_reply = _call_openclaw_local_cli(prompt, agent_id=agent_id, model=model)
            if cli_reply:
                answer = _strip_conversational_prefix(cli_reply)
                provider = "openclaw-local-cli"
                active_model = model

        # 3. Direct Gemini REST API fallback when GEMINI_API_KEY is configured.
        if not answer:
            gem_reply = _call_gemini_api(prompt, model=model)
            if gem_reply:
                answer = _strip_conversational_prefix(gem_reply)
                provider = "gemini-api"
                active_model = model

    # 4. Always-available deterministic local grounded synthesizer.
    if not answer:
        answer = _synthesize_local_answer(query, normalized_mode, context)
        provider = "local-manual-index"
        active_model = "deterministic-bm25"

    return {
        "ok": True,
        "query": query,
        "mode": normalized_mode,
        "answer": answer,
        "provider": provider,
        "model": active_model,
        "safety_warnings": context["safety_warnings"],
        "citations": citations,
    }
