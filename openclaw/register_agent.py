#!/usr/bin/env python3
"""Safely register the passive `studio-rig` agent inside `~/.openclaw/openclaw.json`.

Defaults to `--dry-run` and never prints, logs, or alters secrets/tokens.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
from typing import Any

DEFAULT_AGENT_ID = "studio-rig"
DEFAULT_MODEL = "google/gemini-4-helium"
DEFAULT_CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"

SCRIPT_DIR = Path(__file__).resolve().parent
SKILLS_DIR = SCRIPT_DIR / "skills"


def _abbreviate_home(path: Path) -> str:
    """Display path using `~` prefix rather than a hardcoded home directory."""
    home = Path.home()
    try:
        rel = path.resolve().relative_to(home.resolve())
        return f"~/{rel}"
    except ValueError:
        return str(path)


def build_updated_config(
    config: dict[str, Any],
    *,
    agent_id: str = DEFAULT_AGENT_ID,
    model: str = DEFAULT_MODEL,
    workspace_dir: Path | None = None,
    skills_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return a deep-copied updated config and a secret-free change summary."""
    updated = copy.deepcopy(config)
    workspace_path = (workspace_dir or SCRIPT_DIR).resolve()
    skills_path = (skills_dir or SKILLS_DIR).resolve()

    agents = updated.setdefault("agents", {})
    if not isinstance(agents, dict):
        raise ValueError("Expected `agents` to be a JSON object in openclaw.json")

    entries = agents.setdefault("entries", {})
    if not isinstance(entries, dict):
        raise ValueError("Expected `agents.entries` to be a JSON object in openclaw.json")

    existed = agent_id in entries
    entry = dict(entries.get(agent_id) or {}) if isinstance(entries.get(agent_id), dict) else {}
    entry["workspace"] = str(workspace_path)
    entry["model"] = model
    tools_cfg = dict(entry.get("tools") or {}) if isinstance(entry.get("tools"), dict) else {}
    tools_cfg["profile"] = "minimal"
    entry["tools"] = tools_cfg
    entries[agent_id] = entry

    skills = updated.setdefault("skills", {})
    if not isinstance(skills, dict):
        raise ValueError("Expected `skills` to be a JSON object in openclaw.json")
    load_cfg = skills.setdefault("load", {})
    if not isinstance(load_cfg, dict):
        raise ValueError("Expected `skills.load` to be a JSON object in openclaw.json")
    extra_dirs = load_cfg.setdefault("extraDirs", [])
    if not isinstance(extra_dirs, list):
        raise ValueError("Expected `skills.load.extraDirs` to be a JSON array in openclaw.json")

    skills_dir_str = str(skills_path)
    skills_added = skills_dir_str not in extra_dirs
    if skills_added:
        extra_dirs.append(skills_dir_str)

    summary = {
        "agent_id": agent_id,
        "action": "update" if existed else "create",
        "model": model,
        "workspace": _abbreviate_home(workspace_path),
        "tools_profile": "minimal",
        "skills_extra_dir": _abbreviate_home(skills_path),
        "skills_extra_dir_added": skills_added,
        "ownership_mode": agents.get("ownership", "unset"),
    }
    return updated, summary


def register_agent(
    *,
    config_path: Path = DEFAULT_CONFIG_PATH,
    agent_id: str = DEFAULT_AGENT_ID,
    model: str = DEFAULT_MODEL,
    apply: bool = False,
    workspace_dir: Path | None = None,
    skills_dir: Path | None = None,
) -> dict[str, Any]:
    """Load, validate, preview, and optionally write the OpenClaw agent registration."""
    if not config_path.exists():
        raise FileNotFoundError(f"OpenClaw config not found: {_abbreviate_home(config_path)}")

    raw_text = config_path.read_text(encoding="utf-8")
    original = json.loads(raw_text)
    if not isinstance(original, dict):
        raise ValueError("Expected openclaw.json root to be a JSON object")

    updated, summary = build_updated_config(
        original,
        agent_id=agent_id,
        model=model,
        workspace_dir=workspace_dir,
        skills_dir=skills_dir,
    )

    result: dict[str, Any] = {
        "mode": "apply" if apply else "dry-run",
        "config_path": _abbreviate_home(config_path),
        "backup_path": None,
        "changed": updated != original,
        "summary": summary,
    }

    if apply and result["changed"]:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = config_path.with_name(f"{config_path.name}.{stamp}.bak")
        shutil.copy2(config_path, backup_path)
        tmp_path = config_path.with_name(f"{config_path.name}.tmp")
        tmp_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp_path.replace(config_path)
        result["backup_path"] = _abbreviate_home(backup_path)

    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Register the passive `studio-rig` OpenClaw agent (safe dry-run by default)."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview registration changes without modifying openclaw.json (default).",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="Write registration changes with a timestamped .bak backup.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to openclaw.json (default: ~/.openclaw/openclaw.json).",
    )
    parser.add_argument(
        "--agent-id",
        default=DEFAULT_AGENT_ID,
        help=f"Agent ID to register (default: {DEFAULT_AGENT_ID}).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Model ID for the agent (default: {DEFAULT_MODEL}).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = register_agent(
            config_path=args.config.expanduser(),
            agent_id=args.agent_id,
            model=args.model,
            apply=bool(args.apply),
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1

    print(json.dumps({"ok": True, **result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
