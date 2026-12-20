"""Unit tests for `bridge/advisor.py` and `openclaw/register_agent.py`."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bridge import advisor  # noqa: E402


def _load_register_module():
    spec = importlib.util.spec_from_file_location(
        "openclaw_register_agent",
        REPO_ROOT / "openclaw" / "register_agent.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_retrieve_aux2_internal_effects() -> None:
    ctx = advisor.retrieve_manual_context("AUX 2 internal effects")
    assert ctx["chunks"], "Expected manual chunks for AUX 2 internal effects"
    top_devices = {c["device"] for c in ctx["chunks"][:4]}
    assert "tascam-model-12" in top_devices
    combined = " ".join(c["text"] for c in ctx["chunks"][:4]).lower()
    assert "aux" in combined and ("built-in" in combined or "internal" in combined)
    assert any("AUX OUTPUT 2" in w for w in ctx["safety_warnings"])


def test_retrieve_rc500_feedback_ch910() -> None:
    ctx = advisor.retrieve_manual_context("RC-500 feedback Ch 9/10")
    assert ctx["chunks"]
    assert ctx["troubleshooting"], "Expected critical RC-500 feedback scenario"
    assert ctx["troubleshooting"][0]["id"] == "rc500-feedback"
    assert any("Ch 9/10 AUX 1" in w and "Ch 6 SUB" in w for w in ctx["safety_warnings"])


def test_retrieve_minilogue_filter_cutoff_cc() -> None:
    ctx = advisor.retrieve_manual_context("minilogue filter cutoff CC")
    assert ctx["chunks"]
    assert any(c["device"] == "korg-minilogue" for c in ctx["chunks"][:4])
    assert ctx["midi_devices"], "Expected korg-minilogue MIDI spec"
    top_midi = ctx["midi_devices"][0]
    assert top_midi["id"] == "korg-minilogue"
    matched_ccs = top_midi.get("matched_ccs", [])
    assert any(cc["cc"] == 43 and "Cutoff" in cc["name"] for cc in matched_ccs)


def test_retrieve_casio_442_tuning() -> None:
    ctx = advisor.retrieve_manual_context("Casio 442 tuning")
    assert ctx["chunks"]
    assert any(c["device"] == "casio-tonebank" for c in ctx["chunks"][:4])
    combined = " ".join(c["text"] for c in ctx["chunks"][:4])
    assert "442" in combined
    assert any("442 Hz" in w for w in ctx["safety_warnings"])


def test_retrieve_sm58_phantom_power() -> None:
    ctx = advisor.retrieve_manual_context("SM58 phantom power")
    assert ctx["chunks"]
    assert any(c["device"] in ("shure-mics", "tascam-model-12") for c in ctx["chunks"][:4])
    assert any("+48V = OFF" in w for w in ctx["safety_warnings"])


def test_figure_8_cross_bus_safety_warning() -> None:
    warnings = advisor.detect_safety_warnings(
        "What happens if I turn up Ch 9/10 AUX 1 while Ch 6 SUB is ON?"
    )
    assert any("Figure-8" in w and "Ch 9/10 AUX 1" in w and "Ch 6 SUB" in w for w in warnings)
    assert any("AUX 1" in w and "POST FADER" in w for w in warnings)


@pytest.mark.parametrize("mode", ["search", "troubleshoot", "experiment", "feedback"])
def test_ask_studio_expert_offline_non_personified(mode: str) -> None:
    res = advisor.ask_studio_expert(
        "RC-500 feedback on Ch 9/10 with global pedals on Ch 6",
        mode=mode,
        allow_llm=False,
    )
    assert res["ok"] is True
    assert res["mode"] == mode
    assert res["provider"] == "local-manual-index"
    assert res["model"] == "deterministic-bm25"
    assert res["safety_warnings"]
    assert res["citations"]
    first_cite = res["citations"][0]
    assert set(first_cite.keys()) == {"id", "device_label", "doc", "page", "heading", "snippet"}

    answer = res["answer"]
    assert isinstance(answer, str) and len(answer) > 40
    # Verify zero conversational greeting or first-person pronoun usage.
    assert not re.match(r"^(sure|hello|hi|hey|happy to help|of course)\b", answer, re.I)
    assert not re.search(r"\b(i am|i'm|i can|i will|my name)\b", answer, re.I)


def test_ask_studio_expert_mocked_openclaw_gateway_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            body = {
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Sure! - Set Ch 6 AUX 1 = 0 [TASCAM Model 12 · quick-reference · p. 3].",
                            }
                        ],
                    }
                ]
            }
            return json.dumps(body).encode("utf-8")

    def _fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["payload"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp()

    fake_token = "test-secret-token-value-12345"
    monkeypatch.setenv("OPENCLAW_GATEWAY_TOKEN", fake_token)
    monkeypatch.setenv("OPENCLAW_AGENT_ID", "studio-rig")
    monkeypatch.setenv("OPENCLAW_MODEL", "google/gemini-4-helium")
    monkeypatch.setenv("OPENCLAW_GATEWAY_URL", "http://127.0.0.1:18789")
    monkeypatch.setenv("OPENCLAW_DISABLE_CLI", "1")

    with mock.patch.object(advisor, "_gateway_reachable", return_value=True), \
         mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        res = advisor.ask_studio_expert("Ch 6 pedal return feedback", mode="troubleshoot", allow_llm=True)

    assert res["provider"] == "openclaw-gateway"
    assert res["model"] == "google/gemini-4-helium"
    assert captured["url"] == "http://127.0.0.1:18789/v1/responses"
    assert captured["headers"]["x-openclaw-agent-id"] == "studio-rig"
    assert captured["headers"]["x-openclaw-model"] == "google/gemini-4-helium"
    assert captured["headers"]["authorization"] == f"Bearer {fake_token}"
    assert captured["payload"]["model"] == "openclaw/studio-rig"

    instructions = captured["payload"]["instructions"]
    assert "non-person" in instructions.lower() or "impersonal" in instructions.lower()
    assert "first-person" in instructions.lower()
    assert "greetings" in instructions.lower()

    # Leading greeting stripped cleanly; token never leaked in response.
    assert not res["answer"].lower().startswith("sure")
    assert "Ch 6 AUX 1 = 0" in res["answer"]
    assert fake_token not in json.dumps(res)


def test_register_agent_dry_run_preserves_secrets(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reg = _load_register_module()
    secret_token = "SUPER_SECRET_TOKEN_DO_NOT_PRINT_98765"
    api_secret = "ANOTHER_SECRET_KEY_VALUE_54321"
    cfg_path = tmp_path / "openclaw.json"
    original_cfg = {
        "agents": {
            "ownership": "explicit",
            "entries": {
                "quant": {"workspace": "/tmp/quant", "model": "google/gemini-4-hydrogen"},
            },
        },
        "auth": {"providerKey": api_secret},
        "gateway": {
            "mode": "local",
            "auth": {"mode": "token", "token": secret_token},
        },
    }
    cfg_path.write_text(json.dumps(original_cfg, indent=2), encoding="utf-8")

    rc = reg.main(["--dry-run", "--config", str(cfg_path)])
    captured = capsys.readouterr()

    assert rc == 0
    assert secret_token not in captured.out
    assert secret_token not in captured.err
    assert api_secret not in captured.out
    assert api_secret not in captured.err

    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["mode"] == "dry-run"
    assert payload["changed"] is True
    assert payload["backup_path"] is None
    assert payload["summary"]["agent_id"] == "studio-rig"
    assert payload["summary"]["model"] == "google/gemini-4-helium"
    assert payload["summary"]["tools_profile"] == "minimal"

    # Dry run must leave original file untouched.
    assert json.loads(cfg_path.read_text(encoding="utf-8")) == original_cfg


def test_register_agent_apply_creates_backup_and_keeps_secrets(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reg = _load_register_module()
    secret_token = "KEEP_ME_SAFE_TOKEN_11111"
    cfg_path = tmp_path / "openclaw.json"
    cfg_path.write_text(
        json.dumps(
            {
                "agents": {"ownership": "explicit", "entries": {}},
                "gateway": {"auth": {"mode": "token", "token": secret_token}},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    rc = reg.main(["--apply", "--config", str(cfg_path)])
    captured = capsys.readouterr()
    assert rc == 0
    assert secret_token not in captured.out
    assert secret_token not in captured.err

    backups = list(tmp_path.glob("openclaw.json.*.bak"))
    assert len(backups) == 1

    updated = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert updated["gateway"]["auth"]["token"] == secret_token
    entry = updated["agents"]["entries"]["studio-rig"]
    assert entry["model"] == "google/gemini-4-helium"
    assert entry["tools"]["profile"] == "minimal"
    assert Path(entry["workspace"]).resolve() == (REPO_ROOT / "openclaw").resolve()
    extra_dirs = updated["skills"]["load"]["extraDirs"]
    assert str((REPO_ROOT / "openclaw" / "skills").resolve()) in extra_dirs
