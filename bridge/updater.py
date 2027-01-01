"""Pure-Python stdlib Git version check and fast-forward auto-updater for studio-rig-ai."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _run_git(
    repo_root: Path,
    args: list[str],
    timeout: float = 5.0,
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        check=False,
    )


def get_git_version(repo_root: Path) -> dict[str, Any]:
    """Return compact git commit SHA and branch without modifying the repo."""
    if not (repo_root / ".git").exists() or shutil.which("git") is None:
        return {"git_available": False, "sha": None, "branch": None}
    try:
        sha_proc = _run_git(repo_root, ["rev-parse", "--short", "HEAD"], timeout=2.0)
        br_proc = _run_git(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"], timeout=2.0)
        sha = sha_proc.stdout.strip() if sha_proc.returncode == 0 else None
        branch = br_proc.stdout.strip() if br_proc.returncode == 0 else None
        return {"git_available": True, "sha": sha or None, "branch": branch or None}
    except (OSError, subprocess.SubprocessError):
        return {"git_available": False, "sha": None, "branch": None}


def pull_latest_updates(
    repo_root: Path,
    remote: str = "origin",
    branch: str = "main",
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Safely fast-forward pull updates when the tracked working tree is clean."""
    if not (repo_root / ".git").exists() or shutil.which("git") is None:
        return {
            "ok": False,
            "updated": False,
            "dirty": False,
            "old_sha": None,
            "current_sha": None,
            "py_changed": False,
            "error": "Not a git checkout.",
        }

    try:
        old_short_proc = _run_git(repo_root, ["rev-parse", "--short", "HEAD"], timeout=2.0)
        old_full_proc = _run_git(repo_root, ["rev-parse", "HEAD"], timeout=2.0)
        old_sha = old_short_proc.stdout.strip() if old_short_proc.returncode == 0 else None
        old_full = old_full_proc.stdout.strip() if old_full_proc.returncode == 0 else ""

        status_proc = _run_git(
            repo_root,
            ["status", "--porcelain", "--untracked-files=no"],
            timeout=3.0,
        )
        if status_proc.returncode == 0 and status_proc.stdout.strip():
            return {
                "ok": True,
                "updated": False,
                "dirty": True,
                "old_sha": old_sha,
                "current_sha": old_sha,
                "py_changed": False,
                "message": "Local tracked edits present; skipped pull to preserve local changes.",
            }

        fetch_proc = _run_git(repo_root, ["fetch", "--quiet", remote, branch], timeout=timeout)
        if fetch_proc.returncode != 0:
            return {
                "ok": False,
                "updated": False,
                "dirty": False,
                "old_sha": old_sha,
                "current_sha": old_sha,
                "py_changed": False,
                "error": "Offline or GitHub unreachable.",
            }

        merge_proc = _run_git(repo_root, ["merge", "--ff-only", f"{remote}/{branch}"], timeout=timeout)
        if merge_proc.returncode != 0:
            detail = (merge_proc.stderr or merge_proc.stdout or "").strip() or "Fast-forward merge failed."
            return {
                "ok": False,
                "updated": False,
                "dirty": False,
                "old_sha": old_sha,
                "current_sha": old_sha,
                "py_changed": False,
                "error": detail,
            }

        new_short_proc = _run_git(repo_root, ["rev-parse", "--short", "HEAD"], timeout=2.0)
        new_full_proc = _run_git(repo_root, ["rev-parse", "HEAD"], timeout=2.0)
        new_sha = new_short_proc.stdout.strip() if new_short_proc.returncode == 0 else old_sha
        new_full = new_full_proc.stdout.strip() if new_full_proc.returncode == 0 else old_full

        updated = bool(old_full and new_full and old_full != new_full)
        py_changed = False
        if updated:
            diff_proc = _run_git(repo_root, ["diff", "--name-only", old_full, new_full], timeout=4.0)
            if diff_proc.returncode == 0:
                lines = [ln.strip() for ln in diff_proc.stdout.splitlines() if ln.strip()]
                py_changed = any(ln.startswith("bridge/") and ln.endswith(".py") for ln in lines)

        return {
            "ok": True,
            "updated": updated,
            "dirty": False,
            "old_sha": old_sha,
            "current_sha": new_sha,
            "py_changed": py_changed,
            "message": f"Updated {old_sha} -> {new_sha}" if updated else f"Already up to date ({new_sha})",
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "updated": False,
            "dirty": False,
            "old_sha": None,
            "current_sha": None,
            "py_changed": False,
            "error": "Offline or GitHub timed out.",
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "ok": False,
            "updated": False,
            "dirty": False,
            "old_sha": None,
            "current_sha": None,
            "py_changed": False,
            "error": str(exc),
        }
