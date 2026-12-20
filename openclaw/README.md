# OpenClaw Passive Studio Reference (`studio-rig`)

Non-personified OpenClaw + Gemini Helium technical reference configuration backing `bridge/advisor.py`.

## Layout
- `AGENTS.md` — non-personified output contract and verified hardware safety invariants.
- `skills/studio-rig-reference/SKILL.md` — mode templates (`search`, `troubleshoot`, `experiment`, `feedback`), hardware table, and MIDI CC reference.
- `register_agent.py` — safe registration script targeting `~/.openclaw/openclaw.json` (`--dry-run` by default; `--apply` writes with a timestamped `.bak` backup).

## Registration
Preview changes without modifying `~/.openclaw/openclaw.json`:
```bash
python3 openclaw/register_agent.py --dry-run
```

Apply registration (creates a timestamped `.bak` backup, registers agent `studio-rig` with model `google/gemini-4-helium` and `tools.profile = "minimal"`, and adds `openclaw/skills` to `skills.load.extraDirs`):
```bash
python3 openclaw/register_agent.py --apply
```

Override options:
```bash
python3 openclaw/register_agent.py --apply --model google/gemini-4-helium --agent-id studio-rig
```

## Runtime Resolution Order (`bridge/advisor.py`)
1. OpenClaw Gateway HTTP loopback (`http://127.0.0.1:18789/v1/responses`, fallback `/v1/chat/completions`) with headers `x-openclaw-agent-id: studio-rig` and `x-openclaw-model: <model>`.
2. Embedded OpenClaw CLI (`openclaw agent --local --agent studio-rig --model <model> --json -m <prompt>`, fallback `--agent main`). Set `OPENCLAW_DISABLE_CLI=1` to skip.
3. Direct Gemini REST API when `GEMINI_API_KEY` is present in the environment.
4. Deterministic local manual-index synthesizer (`web/data/manuals-index.json`, `web/data/troubleshooting.json`, `web/data/midi-specs.json`) — always available offline with zero latency.

## Environment Variables
- `OPENCLAW_MODEL` — model identifier override (default: `google/gemini-4-helium`).
- `OPENCLAW_AGENT_ID` — agent identifier override (default: `studio-rig`).
- `OPENCLAW_GATEWAY_URL` — loopback gateway base URL (default: `http://127.0.0.1:18789`).
- `OPENCLAW_GATEWAY_TOKEN` — optional bearer token override (read in memory from `~/.openclaw/openclaw.json` when unset; never printed or logged).
- `OPENCLAW_DISABLE_CLI` — set to `1` to disable the `--local` CLI fallback.
- `GEMINI_API_KEY` — optional fallback key for direct Gemini REST calls.

## Security Notes
- `register_agent.py` never prints, logs, or modifies `gateway.auth.token` or `auth` credentials.
- Agent `studio-rig` uses `tools.profile = "minimal"` for passive read-only technical reference.
