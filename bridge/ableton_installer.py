"""Ableton Live + AbletonOSC discovery, diagnostics, installer/repair, auto-launcher, and CLI doctor.

Pure Python stdlib (zero external packages). All returned paths and log tails redact `$HOME`
and `/Users/<name>` to `~` so diagnostics stay safe to display or share.

CLI usage:
    python3 -m bridge.ableton_installer --doctor
    python3 -m bridge.ableton_installer --install
    python3 -m bridge.ableton_installer --ensure-installed
    python3 -m bridge.ableton_installer --launch [--no-wait]
    python3 -m bridge.ableton_installer --new-session [--force]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .osc_client import AbletonOSCClient

ABLETON_OSC_REPO_URL = "https://github.com/ideoforms/AbletonOSC.git"
ABLETON_OSC_TARBALL_URL = "https://codeload.github.com/ideoforms/AbletonOSC/tar.gz/refs/heads/master"

_USER_HOME_RE = re.compile(r"/Users/[^/\s\"':;,)]+")
_LIVE_VERSION_RE = re.compile(r"Ableton Live\s+(\d+)(?:\.\d+)?", re.IGNORECASE)
_EDITION_RANK: tuple[tuple[str, int], ...] = (
    ("suite", 50),
    ("standard", 40),
    ("trial", 30),
    ("intro", 20),
    ("lite", 10),
)
_STUDIO_USB_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("model 12", "TASCAM Model 12"),
    ("tascam", "TASCAM Audio"),
    ("fa-08", "Roland FA-08"),
    ("roland", "Roland MIDI"),
    ("minilogue", "Korg minilogue"),
    ("korg", "Korg MIDI"),
    ("rc-500", "BOSS RC-500"),
    ("boss", "BOSS Looper"),
)


def _redact_home(text: str | None) -> str:
    """Replace the local home directory and `/Users/<name>` segments with `~`."""
    raw = str(text or "")
    if not raw:
        return ""
    home_str = str(Path.home())
    if home_str and home_str != "/":
        raw = raw.replace(home_str, "~")
    return _USER_HOME_RE.sub("~", raw)


def _is_valid_ableton_osc_dir(script_dir: Path) -> bool:
    return (
        script_dir.is_dir()
        and (script_dir / "__init__.py").is_file()
        and (script_dir / "manager.py").is_file()
        and (script_dir / "abletonosc" / "song.py").is_file()
    )


def _app_sort_key(app_path: Path) -> tuple[int, int, str]:
    name = app_path.name
    m = _LIVE_VERSION_RE.search(name)
    major = int(m.group(1)) if m else 0
    low = name.lower()
    edition = 0
    for key, rank in _EDITION_RANK:
        if key in low:
            edition = rank
            break
    return (major, edition, name)


def find_ableton_apps() -> list[Path]:
    """Discover installed Ableton Live `.app` bundles, newest/highest edition first."""
    candidates: dict[str, Path] = {}
    search_roots = [Path("/Applications"), Path.home() / "Applications"]
    for root in search_roots:
        if not root.is_dir():
            continue
        for entry in root.glob("Ableton Live*.app"):
            if entry.is_dir():
                candidates[str(entry.resolve())] = entry

    if not candidates and sys.platform == "darwin" and shutil.which("mdfind"):
        try:
            proc = subprocess.run(
                ["mdfind", 'kMDItemCFBundleIdentifier == "com.ableton.live"'],
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    p = Path(line.strip())
                    if p.suffix == ".app" and p.is_dir():
                        candidates[str(p.resolve())] = p
        except (OSError, subprocess.SubprocessError):
            pass

    return sorted(candidates.values(), key=_app_sort_key, reverse=True)


def is_ableton_running() -> bool:
    """Return True if an Ableton Live process is currently running."""
    try:
        proc = subprocess.run(
            ["ps", "-axo", "comm"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        if proc.returncode != 0:
            return False
        for line in proc.stdout.splitlines():
            comm = line.strip()
            if not comm:
                continue
            if comm.endswith("/Contents/MacOS/Live") or (
                "Ableton Live" in comm and comm.endswith("/Live")
            ):
                return True
        return False
    except (OSError, subprocess.SubprocessError):
        return False


def _parse_library_cfg_user_lib(cfg_path: Path) -> Path | None:
    try:
        tree = ET.parse(cfg_path)
    except (OSError, ET.ParseError):
        return None
    root = tree.getroot()
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag in ("UserLibraryPath", "LibraryPath"):
            val = (elem.attrib.get("Value") or elem.text or "").strip()
            if val:
                candidate = Path(val).expanduser()
                if candidate.is_dir():
                    return candidate
        elif tag == "UserLibrary":
            for child in elem.iter():
                ctag = child.tag.split("}")[-1]
                if ctag in ("Path", "ProjectPath"):
                    val = (child.attrib.get("Value") or child.text or "").strip()
                    if val:
                        candidate = Path(val).expanduser()
                        if candidate.is_dir():
                            return candidate
    return None


def find_ableton_remote_script_dirs() -> dict[str, Any]:
    """Locate default User Library, custom `Library.cfg`, and writable app-bundle script dirs."""
    home = Path.home()
    default_user_lib = home / "Music" / "Ableton" / "User Library"
    default_rs = default_user_lib / "Remote Scripts"
    user_libs: list[Path] = [default_user_lib]
    remote_script_dirs: list[Path] = [default_rs]
    custom_dirs: list[Path] = []

    prefs_root = home / "Library" / "Preferences" / "Ableton"
    if prefs_root.is_dir():
        for cfg in sorted(prefs_root.glob("Live */Library.cfg"), reverse=True):
            lib_path = _parse_library_cfg_user_lib(cfg)
            if lib_path and lib_path not in user_libs:
                user_libs.append(lib_path)
                rs_dir = lib_path / "Remote Scripts"
                if rs_dir not in remote_script_dirs:
                    remote_script_dirs.append(rs_dir)
                    custom_dirs.append(rs_dir)

    app_bundle_dirs: list[Path] = []
    for app in find_ableton_apps():
        bundle_rs = app / "Contents" / "App-Resources" / "MIDI Remote Scripts"
        if bundle_rs.is_dir() and os.access(bundle_rs, os.W_OK):
            app_bundle_dirs.append(bundle_rs)
            if bundle_rs not in remote_script_dirs:
                remote_script_dirs.append(bundle_rs)

    return {
        "default_remote_scripts_dir": default_rs,
        "user_libraries": user_libs,
        "custom_remote_scripts_dirs": custom_dirs,
        "writable_app_bundle_dirs": app_bundle_dirs,
        "all_dirs": remote_script_dirs,
    }


def find_studio_template_als(repo_root: Path | None = None) -> Path | None:
    """Locate a saved `StudioRig_Template.als` file if present."""
    dirs = find_ableton_remote_script_dirs()
    candidates: list[Path] = []
    for lib in dirs["user_libraries"]:
        candidates.append(lib / "Templates" / "StudioRig_Template.als")
        candidates.append(lib / "Templates" / "Studio Rig.als")
    if repo_root is not None:
        candidates.append(Path(repo_root) / "ableton" / "StudioRig_Template.als")
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _check_udp_11000_listening(port: int = 11000) -> bool | None:
    """Best-effort check whether a process is bound to UDP `port` via `lsof`."""
    lsof_bin = shutil.which("lsof")
    if not lsof_bin:
        return None
    try:
        proc = subprocess.run(
            [lsof_bin, "-nP", f"-iUDP:{int(port)}"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
            return len(lines) > 1
        return False
    except (OSError, subprocess.SubprocessError):
        return None


def _read_ableton_osc_log_tail(script_dirs: list[Path], max_lines: int = 6) -> list[str]:
    for rs_dir in script_dirs:
        log_path = rs_dir / "AbletonOSC" / "logs" / "abletonosc.log"
        if log_path.is_file():
            try:
                lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                return [_redact_home(ln) for ln in lines[-max_lines:] if ln.strip()]
            except OSError:
                continue
    return []


def _read_ableton_live_log_errors(max_lines: int = 5) -> list[str]:
    prefs_root = Path.home() / "Library" / "Preferences" / "Ableton"
    if not prefs_root.is_dir():
        return []
    logs = sorted(prefs_root.glob("Live */Log.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not logs:
        return []
    try:
        text = logs[0].read_text(encoding="utf-8", errors="replace")
        hits = [
            _redact_home(ln.strip())
            for ln in text.splitlines()
            if ("AbletonOSC" in ln or "RemoteScriptError" in ln)
        ]
        return hits[-max_lines:]
    except OSError:
        return []


def _walk_usb_items(items: Any, out: list[str]) -> None:
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("_name") or "").strip()
        if name:
            out.append(name)
        children = item.get("_items")
        if children:
            _walk_usb_items(children, out)


def probe_hardware_devices() -> dict[str, Any]:
    """Inspect macOS CoreAudio and USB trees for the TASCAM Model 12 and connected studio gear."""
    if sys.platform != "darwin" or not shutil.which("system_profiler"):
        return {
            "ok": False,
            "model_12_audio_detected": False,
            "audio_devices": [],
            "usb_studio_gear": [],
            "note": "system_profiler unavailable on this platform.",
        }

    try:
        proc = subprocess.run(
            ["system_profiler", "SPAudioDataType", "SPUSBDataType", "-json"],
            capture_output=True,
            text=True,
            timeout=4.0,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {
                "ok": False,
                "model_12_audio_detected": False,
                "audio_devices": [],
                "usb_studio_gear": [],
                "note": "system_profiler returned no data.",
            }
        data = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "model_12_audio_detected": False,
            "audio_devices": [],
            "usb_studio_gear": [],
            "note": _redact_home(str(exc)),
        }

    audio_devices: list[dict[str, Any]] = []
    model_12_audio = False
    for section in data.get("SPAudioDataType") or []:
        for dev in section.get("_items") or []:
            if not isinstance(dev, dict):
                continue
            name = str(dev.get("_name") or "").strip()
            if not name:
                continue
            is_m12 = "model 12" in name.lower()
            if is_m12:
                model_12_audio = True
            audio_devices.append(
                {
                    "name": name,
                    "inputs": dev.get("coreaudio_device_input"),
                    "outputs": dev.get("coreaudio_device_output"),
                    "is_model_12": is_m12,
                }
            )

    usb_names: list[str] = []
    _walk_usb_items(data.get("SPUSBDataType") or [], usb_names)
    studio_gear: list[dict[str, str]] = []
    seen_gear: set[str] = set()
    for name in usb_names:
        low = name.lower()
        for needle, label in _STUDIO_USB_KEYWORDS:
            if needle in low and name not in seen_gear:
                seen_gear.add(name)
                studio_gear.append({"name": name, "matched": label})
                break

    return {
        "ok": True,
        "model_12_audio_detected": model_12_audio,
        "audio_devices": audio_devices,
        "usb_studio_gear": studio_gear,
    }


def _safe_extract_tar(tf: tarfile.TarFile, dest: Path) -> None:
    dest_resolved = dest.resolve()
    for member in tf.getmembers():
        if member.issym() or member.islnk():
            continue
        target = (dest_resolved / member.name).resolve()
        try:
            target.relative_to(dest_resolved)
        except ValueError:
            raise ValueError(f"Unsafe archive member path: {member.name}")
        tf.extract(member, dest_resolved)


def _stage_ableton_osc(staging_root: Path) -> tuple[Path, str]:
    """Download upstream AbletonOSC into `staging_root`, via `git` or HTTPS tarball fallback."""
    clone_dest = staging_root / "AbletonOSC"
    git_bin = shutil.which("git")
    if git_bin:
        try:
            proc = subprocess.run(
                [git_bin, "clone", "--depth", "1", ABLETON_OSC_REPO_URL, str(clone_dest)],
                capture_output=True,
                text=True,
                timeout=30.0,
                check=False,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            )
            if proc.returncode == 0 and _is_valid_ableton_osc_dir(clone_dest):
                return clone_dest, "git"
        except (OSError, subprocess.SubprocessError):
            pass
        shutil.rmtree(clone_dest, ignore_errors=True)

    tar_path = staging_root / "abletonosc.tar.gz"
    req = urllib.request.Request(ABLETON_OSC_TARBALL_URL, headers={"User-Agent": "studio-rig-ai"})
    with urllib.request.urlopen(req, timeout=20.0) as resp:
        tar_path.write_bytes(resp.read())

    extract_dir = staging_root / "extracted"
    extract_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path, "r:gz") as tf:
        _safe_extract_tar(tf, extract_dir)

    if _is_valid_ableton_osc_dir(extract_dir):
        return extract_dir, "tarball"
    for child in extract_dir.iterdir():
        if child.is_dir() and _is_valid_ableton_osc_dir(child):
            return child, "tarball"
    raise RuntimeError("Downloaded AbletonOSC archive is missing __init__.py, manager.py, or abletonosc/song.py.")


def _copy_ableton_osc(src: Path, dest: Path) -> None:
    """Install `src` cleanly into `dest`, preserving any existing `logs/` directory."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    saved_logs: Path | None = None
    with tempfile.TemporaryDirectory(prefix="abletonosc_logs_") as log_tmp:
        existing_logs = dest / "logs"
        if existing_logs.is_dir():
            saved_logs = Path(log_tmp) / "logs"
            shutil.copytree(existing_logs, saved_logs)

        if dest.exists():
            shutil.rmtree(dest)

        shutil.copytree(
            src,
            dest,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".DS_Store"),
        )
        if saved_logs is not None and saved_logs.is_dir():
            target_logs = dest / "logs"
            if target_logs.exists():
                shutil.rmtree(target_logs)
            shutil.copytree(saved_logs, target_logs)

    if sys.platform == "darwin" and shutil.which("xattr"):
        try:
            subprocess.run(["xattr", "-cr", str(dest)], capture_output=True, timeout=5.0, check=False)
        except (OSError, subprocess.SubprocessError):
            pass


def install_or_repair_ableton_osc(target_dirs: list[Path] | None = None) -> dict[str, Any]:
    """Install or repair the upstream `ideoforms/AbletonOSC` Remote Script."""
    if target_dirs is None:
        rs_info = find_ableton_remote_script_dirs()
        targets: list[Path] = [rs_info["default_remote_scripts_dir"], *rs_info["custom_remote_scripts_dirs"], *rs_info["writable_app_bundle_dirs"]]
    else:
        targets = [Path(p) for p in target_dirs]

    # Deduplicate preserving order.
    deduped: list[Path] = []
    seen: set[str] = set()
    for t in targets:
        key = str(t.expanduser())
        if key not in seen:
            seen.add(key)
            deduped.append(t.expanduser())

    if not deduped:
        return {
            "ok": False,
            "installed_dirs": [],
            "method": None,
            "error": "No Ableton Remote Scripts target directory found.",
        }

    with tempfile.TemporaryDirectory(prefix="studio_rig_osc_") as tmp:
        try:
            staged_src, method = _stage_ableton_osc(Path(tmp))
        except (OSError, RuntimeError, ValueError, urllib.error.URLError, tarfile.TarError) as exc:
            # If offline and a valid installation already exists, report it cleanly.
            existing = [d / "AbletonOSC" for d in deduped if _is_valid_ableton_osc_dir(d / "AbletonOSC")]
            if existing:
                return {
                    "ok": True,
                    "installed_dirs": [_redact_home(str(p)) for p in existing],
                    "method": "existing",
                    "message": "Offline; existing valid AbletonOSC installation kept.",
                }
            return {
                "ok": False,
                "installed_dirs": [],
                "method": None,
                "error": _redact_home(f"Failed to download AbletonOSC: {exc}"),
            }

        installed: list[str] = []
        errors: list[str] = []
        for rs_dir in deduped:
            dest = rs_dir / "AbletonOSC"
            try:
                _copy_ableton_osc(staged_src, dest)
                installed.append(_redact_home(str(dest)))
            except OSError as exc:
                errors.append(_redact_home(f"{dest}: {exc}"))

    if not installed:
        return {
            "ok": False,
            "installed_dirs": [],
            "method": method,
            "error": "; ".join(errors) or "Could not install AbletonOSC into any target folder.",
        }

    msg = f"Installed/repaired AbletonOSC ({method}) in {len(installed)} location(s). Restart Ableton Live if it is open."
    return {
        "ok": True,
        "installed_dirs": installed,
        "method": method,
        "warnings": errors,
        "message": msg,
    }


def diagnose_ableton_connection(
    osc_client: AbletonOSCClient,
    repo_root: Path | None = None,
    include_hardware: bool = False,
) -> dict[str, Any]:
    """Run non-destructive diagnostics on Ableton Live, AbletonOSC, UDP 11000, and logs."""
    apps = find_ableton_apps()
    rs_info = find_ableton_remote_script_dirs()
    all_rs_dirs: list[Path] = rs_info["all_dirs"]
    valid_installs = [d / "AbletonOSC" for d in all_rs_dirs if _is_valid_ableton_osc_dir(d / "AbletonOSC")]
    script_installed = bool(valid_installs)
    script_compiled = any(
        (p / "__pycache__").is_dir() or (p / "abletonosc" / "__pycache__").is_dir() or (p / "logs" / "abletonosc.log").is_file()
        for p in valid_installs
    )
    ableton_running = is_ableton_running()
    udp_listening = _check_udp_11000_listening(osc_client.port)
    ping = osc_client.ping(timeout=0.4)
    connected = bool(ping.get("reachable"))
    template_als = find_studio_template_als(repo_root)
    osc_log_tail = _read_ableton_osc_log_tail(all_rs_dirs)
    live_log_errors = _read_ableton_live_log_errors()
    last_osc_error = _redact_home(osc_client.last_osc_error or "")

    if connected:
        status = "connected"
        headline = f"Ableton Live {ping.get('version') or ''} connected 1:1 via AbletonOSC (UDP {osc_client.port}).".strip()
        steps: list[str] = []
    elif not apps:
        status = "ableton_not_installed"
        headline = "Ableton Live was not found in /Applications."
        steps = [
            "Install Ableton Live 11 or 12 into /Applications.",
            "Click INSTALL / REPAIR ABLETONOSC so the Remote Script is ready on first launch.",
        ]
    elif not script_installed:
        status = "script_missing"
        headline = "AbletonOSC Remote Script is not installed in Ableton's User Library."
        steps = [
            "Click INSTALL / REPAIR ABLETONOSC to install it cleanly.",
            "Click OPEN ABLETON (or restart Ableton Live).",
            "In Ableton Settings (Cmd+,) -> Link, Tempo & MIDI, select Control Surface = AbletonOSC (Input/Output = None).",
        ]
    elif not ableton_running:
        status = "ableton_not_running"
        headline = f"Ableton Live ({apps[0].name}) is closed."
        steps = [
            "Click OPEN ABLETON (or NEW ABLETON SESSION) to launch Live automatically.",
            "If this is the first time, pick Control Surface = AbletonOSC in Settings (Cmd+,) -> Link, Tempo & MIDI.",
        ]
    elif not script_compiled:
        status = "restart_ableton"
        headline = "AbletonOSC is installed, but Ableton hasn't loaded it yet."
        steps = [
            "Quit Ableton Live completely (Cmd+Q) and reopen it so Live scans Remote Scripts.",
            "Then open Settings (Cmd+,) -> Link, Tempo & MIDI and pick Control Surface = AbletonOSC.",
        ]
    else:
        status = "select_control_surface"
        headline = "Ableton Live is running, but AbletonOSC is not answering on UDP 11000."
        steps = [
            "Open Ableton Settings (Cmd+,) -> Link, Tempo & MIDI.",
            "Set Control Surface = AbletonOSC, Input = None, Output = None.",
            "Watch Ableton's bottom status bar for 'AbletonOSC: Listening for OSC on port 11000', then click TEST LINK.",
        ]

    payload: dict[str, Any] = {
        "ok": True,
        "status": status,
        "connected": connected,
        "headline": headline,
        "steps": steps,
        "apps": [a.name for a in apps],
        "primary_app": apps[0].name if apps else None,
        "script_installed": script_installed,
        "script_compiled": script_compiled,
        "installed_dirs": [_redact_home(str(p)) for p in valid_installs],
        "target_dir": _redact_home(str(rs_info["default_remote_scripts_dir"] / "AbletonOSC")),
        "ableton_running": ableton_running,
        "udp_11000_listening": udp_listening,
        "osc": ping,
        "template_als": _redact_home(str(template_als)) if template_als else None,
        "osc_log_tail": osc_log_tail,
        "live_log_errors": live_log_errors,
        "last_osc_error": last_osc_error or None,
    }
    if include_hardware:
        payload["hardware"] = probe_hardware_devices()
    return payload


def launch_ableton_live(
    osc_client: AbletonOSCClient,
    repo_root: Path | None = None,
    use_template: bool = True,
    wait_for_osc: bool = True,
    wait_timeout: float = 22.0,
) -> dict[str, Any]:
    """Auto-install AbletonOSC if missing, launch Ableton Live, and optionally wait for UDP 11000."""
    rs_info = find_ableton_remote_script_dirs()
    install_res: dict[str, Any] | None = None
    if not any(_is_valid_ableton_osc_dir(d / "AbletonOSC") for d in rs_info["all_dirs"]):
        install_res = install_or_repair_ableton_osc()

    apps = find_ableton_apps()
    if not apps:
        return {
            "ok": False,
            "launched": False,
            "status": "ableton_not_installed",
            "app": None,
            "was_running": False,
            "osc_reachable": False,
            "ableton_version": None,
            "install_result": install_res,
            "error": "Ableton Live was not found in /Applications.",
            "diagnostics": diagnose_ableton_connection(osc_client, repo_root=repo_root),
        }

    app = apps[0]
    was_running = is_ableton_running()
    template = find_studio_template_als(repo_root) if (use_template and not was_running) else None
    cmd = ["open", "-a", str(app)]
    if template is not None:
        cmd.append(str(template))

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10.0, check=False)
        if proc.returncode != 0:
            return {
                "ok": False,
                "launched": False,
                "status": "launch_failed",
                "app": app.name,
                "was_running": was_running,
                "osc_reachable": False,
                "ableton_version": None,
                "install_result": install_res,
                "error": _redact_home(proc.stderr.strip() or f"open exited with code {proc.returncode}"),
                "diagnostics": diagnose_ableton_connection(osc_client, repo_root=repo_root),
            }
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "ok": False,
            "launched": False,
            "status": "launch_failed",
            "app": app.name,
            "was_running": was_running,
            "osc_reachable": False,
            "ableton_version": None,
            "install_result": install_res,
            "error": _redact_home(str(exc)),
            "diagnostics": diagnose_ableton_connection(osc_client, repo_root=repo_root),
        }

    ping: dict[str, Any] = {"reachable": False, "version": None}
    if wait_for_osc and not osc_client.dry_run:
        effective_timeout = min(float(wait_timeout), 3.5) if was_running else float(wait_timeout)
        deadline = time.monotonic() + max(0.5, effective_timeout)
        while time.monotonic() < deadline:
            ping = osc_client.ping(timeout=0.35)
            if ping.get("reachable"):
                break
            time.sleep(0.45)

    diag = diagnose_ableton_connection(osc_client, repo_root=repo_root)
    return {
        "ok": True,
        "launched": True,
        "was_running": was_running,
        "app": app.name,
        "template": _redact_home(str(template)) if template else None,
        "osc_reachable": bool(ping.get("reachable") or diag.get("connected")),
        "ableton_version": ping.get("version") or (diag.get("osc") or {}).get("version"),
        "install_result": install_res,
        "diagnostics": diag,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Studio Rig AI — Ableton Live & AbletonOSC helper")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--doctor", action="store_true", help="Print full JSON diagnostics + hardware probe")
    group.add_argument("--install", action="store_true", help="Install or repair AbletonOSC Remote Script")
    group.add_argument("--ensure-installed", action="store_true", help="Install AbletonOSC quietly only if missing")
    group.add_argument("--launch", action="store_true", help="Launch Ableton Live and wait for AbletonOSC")
    group.add_argument("--launch-no-wait", action="store_true", help="Launch Ableton Live if not already running")
    group.add_argument("--new-session", action="store_true", help="Launch Ableton if closed and build a fresh 9-track session")
    parser.add_argument("--force", action="store_true", help="Allow --new-session to clear existing clips")
    parser.add_argument("--preset", default="full_band", help="Preset for --new-session (default: full_band)")
    parser.add_argument("--osc-host", default="127.0.0.1")
    parser.add_argument("--osc-port", type=int, default=11000)
    parser.add_argument("--osc-reply-port", type=int, default=11001)
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    osc = AbletonOSCClient(host=args.osc_host, port=args.osc_port, reply_port=args.osc_reply_port)

    if args.doctor:
        print(json.dumps(diagnose_ableton_connection(osc, repo_root=repo_root, include_hardware=True), indent=2))
        return 0

    if args.install:
        res = install_or_repair_ableton_osc()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    if args.ensure_installed:
        rs_info = find_ableton_remote_script_dirs()
        if any(_is_valid_ableton_osc_dir(d / "AbletonOSC") for d in rs_info["all_dirs"]):
            return 0
        res = install_or_repair_ableton_osc()
        if res.get("ok"):
            print(f"[OK] {res.get('message')}")
            return 0
        print(f"[WARN] {res.get('error')}", file=sys.stderr)
        return 1

    if args.launch_no_wait:
        if is_ableton_running():
            return 0
        res = launch_ableton_live(osc, repo_root=repo_root, use_template=True, wait_for_osc=False)
        if res.get("ok"):
            print(f"[OK] Opened {res.get('app')}")
            return 0
        print(f"[WARN] {res.get('error')}", file=sys.stderr)
        return 1

    if args.launch:
        res = launch_ableton_live(osc, repo_root=repo_root, use_template=True, wait_for_osc=True)
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    if args.new_session:
        from .ableton_session import AbletonSessionManager

        launch_res = None
        if not osc.ping(timeout=0.35).get("reachable"):
            launch_res = launch_ableton_live(osc, repo_root=repo_root, use_template=False, wait_for_osc=True)
            if not launch_res.get("osc_reachable"):
                print(json.dumps({"ok": False, "launch": launch_res}, indent=2))
                return 1
        mgr = AbletonSessionManager(osc)
        sess_res = mgr.start_new_session(preset=args.preset, force_clear=bool(args.force))
        print(json.dumps({"ok": sess_res.get("ok"), "launch": launch_res, "session": sess_res}, indent=2))
        return 0 if sess_res.get("ok") else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
