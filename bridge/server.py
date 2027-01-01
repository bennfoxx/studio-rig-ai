"""Unified local HTTP + JSON API bridge server for studio-rig-ai.

Serves static assets from ``web/`` and exposes JSON endpoints for AbletonOSC,
local Whisper STT / close-talk PTT gating, beatbox/doumbek drum capture,
and grounded manual/signal-chain reference queries.

Usage:
    python3 -m bridge.server --host 127.0.0.1 --port 8765 [--dry-run]
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import mimetypes
import os
import shutil
import socket
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bridge.ableton_installer import (
    diagnose_ableton_connection,
    install_or_repair_ableton_osc,
    launch_ableton_live,
)
from bridge.ableton_session import AbletonSessionManager
from bridge.drum_capture import notes_to_osc_clip, synthesize_test_beat_wav, wav_to_drum_notes
from bridge.intents import execute_command
from bridge.osc_client import AbletonOSCClient
from bridge.ptt_whisper import (
    compute_wav_levels,
    detect_stt_backends,
    list_audio_input_devices,
    transcribe_audio_bytes,
)
from bridge.updater import get_git_version, pull_latest_updates

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WEB_DIR = REPO_ROOT / "web"
MAX_JSON_BODY_BYTES = 24 * 1024 * 1024  # 24 MiB ceiling for WAV base64 payloads

_EXTRA_MIME_TYPES = {
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}


def _decode_base64_payload(raw_b64: str) -> bytes:
    """Decode base64 string (supporting optional ``data:...;base64,`` prefix)."""
    cleaned = (raw_b64 or "").strip()
    if not cleaned:
        return b""
    if cleaned.startswith("data:") and "," in cleaned:
        cleaned = cleaned.split(",", 1)[1].strip()
    return base64.b64decode(cleaned, validate=True)


def probe_openclaw_status(
    host: str = "127.0.0.1",
    port: int = 18789,
    timeout: float = 0.15,
) -> dict[str, Any]:
    """Non-blocking loopback probe for the OpenClaw gateway + CLI presence (no secrets)."""
    gateway_reachable = False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            gateway_reachable = True
    except OSError:
        gateway_reachable = False

    return {
        "gateway_reachable": gateway_reachable,
        "gateway_host": host,
        "gateway_port": port,
        "cli_installed": shutil.which("openclaw") is not None,
        "target_model": os.environ.get("OPENCLAW_MODEL", "google/gemini-4-helium").strip()
        or "google/gemini-4-helium",
    }


class StudioBridgeContext:
    """Shared thread-safe configuration and OSC client for HTTP request handlers."""

    def __init__(
        self,
        osc_client: AbletonOSCClient,
        web_dir: Path = DEFAULT_WEB_DIR,
    ) -> None:
        self.osc = osc_client
        self.session = AbletonSessionManager(osc_client)
        self.web_dir = Path(web_dir).resolve()


class StudioHTTPServer(ThreadingHTTPServer):
    """Threaded stdlib HTTP server with fast address reuse and daemon worker threads."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        context: StudioBridgeContext,
    ) -> None:
        self.context = context
        super().__init__(server_address, RequestHandlerClass)


class StudioRequestHandler(BaseHTTPRequestHandler):
    """Handles static web console assets and ``/api/*`` JSON endpoints."""

    server: StudioHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"[bridge] {self.address_string()} - {format % args}\n")

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        length_hdr = self.headers.get("Content-Length")
        if not length_hdr:
            return {}
        try:
            length = int(length_hdr)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            raise ValueError(f"Request body too large ({length} bytes).")
        raw = self.rfile.read(length) if length else b""
        if not raw.strip():
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON request body must be an object.")
        return parsed

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        parsed_url = urlparse(self.path)
        path = parsed_url.path

        if path == "/api/status":
            self._handle_status()
            return
        if path == "/api/ableton/state":
            self._handle_ableton_state()
            return
        if path == "/api/ableton/diagnostics":
            self._handle_ableton_diagnostics(parsed_url.query)
            return
        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Unknown endpoint: {path}"})
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/command":
            self._handle_command(body)
        elif path == "/api/ptt":
            self._handle_ptt(body)
        elif path == "/api/drum-capture":
            self._handle_drum_capture(body)
        elif path == "/api/ask":
            self._handle_ask(body)
        elif path == "/api/ableton/setup-rig":
            self._handle_ableton_setup_rig(body)
        elif path == "/api/ableton/track":
            self._handle_ableton_track(body)
        elif path == "/api/ableton/transport":
            self._handle_ableton_transport(body)
        elif path == "/api/ableton/install-osc":
            self._handle_ableton_install_osc()
        elif path == "/api/ableton/test":
            self._handle_ableton_test()
        elif path == "/api/ableton/launch":
            self._handle_ableton_launch(body)
        elif path == "/api/ableton/new-session":
            self._handle_ableton_new_session(body)
        elif path == "/api/system/update":
            self._handle_system_update(body)
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Unknown endpoint: {path}"})

    # ------------------------------------------------------------------
    # Static file serving
    # ------------------------------------------------------------------

    def _serve_static(self, raw_path: str) -> None:
        web_dir = self.server.context.web_dir
        rel_path = unquote(raw_path).lstrip("/")
        if not rel_path:
            rel_path = "index.html"

        try:
            candidate = (web_dir / rel_path).resolve()
            candidate.relative_to(web_dir)
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Forbidden path"})
            return

        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"File not found: /{rel_path}"})
            return

        ext = candidate.suffix.lower()
        content_type = _EXTRA_MIME_TYPES.get(ext) or mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        data = candidate.read_bytes()

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------------------------
    # API handlers
    # ------------------------------------------------------------------

    def _handle_status(self) -> None:
        ctx = self.server.context
        payload = {
            "ok": True,
            "dry_run": ctx.osc.dry_run,
            "version": get_git_version(REPO_ROOT),
            "osc": ctx.osc.ping(timeout=0.2),
            "stt": detect_stt_backends(),
            "audio_inputs": list_audio_input_devices(),
            "openclaw": probe_openclaw_status(host="127.0.0.1", port=18789, timeout=0.15),
        }
        self._send_json(HTTPStatus.OK, payload)

    def _handle_system_update(self, body: dict[str, Any]) -> None:
        res = pull_latest_updates(REPO_ROOT)
        allow_restart = bool(body.get("allow_restart", True)) and not self.server.context.osc.dry_run
        restarting = bool(res.get("ok") and res.get("updated") and res.get("py_changed") and allow_restart)
        res["restarting"] = restarting
        status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_GATEWAY
        self._send_json(status, res)
        if restarting:
            def _exec_restart() -> None:
                os.execv(sys.executable, [sys.executable, "-m", "bridge.server", *sys.argv[1:]])

            timer = threading.Timer(0.35, _exec_restart)
            timer.daemon = True
            timer.start()

    def _apply_execution_to_session(self, result: dict[str, Any], execute_osc: bool) -> None:
        if not execute_osc:
            return
        session = self.server.context.session
        osc_actions = result.get("osc_actions") or []
        if osc_actions:
            session.apply_osc_actions(osc_actions)
        for p_action in result.get("pipeline_actions") or []:
            act = p_action.get("action")
            params = p_action.get("params") or {}
            if act == "setup_studio_tracks":
                preset = str(params.get("preset") or "full_band")
                setup_res = session.setup_studio_tracks(preset=preset)
                result.setdefault("osc_results", []).extend(setup_res.get("osc_results") or [])
            elif act == "duplicate_track":
                bp_idx = int(params.get("blueprint_index", 0))
                resolved = session.resolve_blueprint_indices(bp_idx, layer=1)
                if resolved:
                    dup_res = session.duplicate_track(resolved[0])
                    result.setdefault("osc_results", []).extend(dup_res.get("osc_results") or [])
                    p_action["created_name"] = dup_res.get("created_name")
                    p_action["created_index"] = dup_res.get("created_index")
            elif act == "open_ableton_session":
                if not self.server.context.osc.dry_run:
                    launch_res = launch_ableton_live(
                        self.server.context.osc,
                        repo_root=REPO_ROOT,
                        use_template=not bool(params.get("build_rig", True)),
                        wait_for_osc=True,
                    )
                    p_action["launched"] = bool(launch_res.get("launched"))
                    p_action["osc_reachable"] = bool(launch_res.get("osc_reachable"))
                    if params.get("build_rig") and launch_res.get("osc_reachable"):
                        setup_res = session.setup_studio_tracks(preset="full_band")
                        result.setdefault("osc_results", []).extend(setup_res.get("osc_results") or [])
                elif params.get("build_rig"):
                    setup_res = session.setup_studio_tracks(preset="full_band")
                    result.setdefault("osc_results", []).extend(setup_res.get("osc_results") or [])

    def _handle_ableton_state(self) -> None:
        self._send_json(HTTPStatus.OK, self.server.context.session.get_state(refresh_live=True))

    def _handle_ableton_diagnostics(self, query_string: str) -> None:
        include_hw = "hardware=1" in (query_string or "") or "hardware=true" in (query_string or "").lower()
        diag = diagnose_ableton_connection(
            self.server.context.osc,
            repo_root=REPO_ROOT,
            include_hardware=include_hw,
        )
        self._send_json(HTTPStatus.OK, diag)

    def _handle_ableton_install_osc(self) -> None:
        install_res = install_or_repair_ableton_osc()
        diag = diagnose_ableton_connection(self.server.context.osc, repo_root=REPO_ROOT)
        status = HTTPStatus.OK if install_res.get("ok") else HTTPStatus.BAD_GATEWAY
        self._send_json(
            status,
            {
                **install_res,
                "diagnostics": diag,
            },
        )

    def _handle_ableton_test(self) -> None:
        ctx = self.server.context
        test_res = ctx.osc.test_ping(timeout=0.5)
        state = ctx.session.get_state(refresh_live=bool(test_res.get("reachable")))
        diag = diagnose_ableton_connection(ctx.osc, repo_root=REPO_ROOT)
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": bool(test_res.get("ok")),
                "test": test_res,
                "state": state,
                "diagnostics": diag,
            },
        )

    def _handle_ableton_launch(self, body: dict[str, Any]) -> None:
        ctx = self.server.context
        use_template = bool(body.get("use_template", True))
        wait_for_osc = bool(body.get("wait_for_osc", True))
        build_rig = bool(body.get("build_rig", False))
        preset = str(body.get("preset") or "full_band").strip().lower()

        launch_res = launch_ableton_live(
            ctx.osc,
            repo_root=REPO_ROOT,
            use_template=use_template,
            wait_for_osc=wait_for_osc,
        )
        if build_rig and launch_res.get("osc_reachable"):
            ctx.session.setup_studio_tracks(preset=preset)
        state = ctx.session.get_state(refresh_live=bool(launch_res.get("osc_reachable")))
        status = HTTPStatus.OK if launch_res.get("ok") else HTTPStatus.SERVICE_UNAVAILABLE
        self._send_json(
            status,
            {
                "ok": bool(launch_res.get("ok")),
                "launch": launch_res,
                "diagnostics": launch_res.get("diagnostics"),
                "state": state,
            },
        )

    def _handle_ableton_new_session(self, body: dict[str, Any]) -> None:
        ctx = self.server.context
        preset = str(body.get("preset") or "full_band").strip().lower()
        force_clear = bool(body.get("force_clear", False))
        allow_shadow = bool(body.get("allow_shadow", True))
        raw_tempo = body.get("tempo")
        tempo: float | None = None
        if raw_tempo is not None and raw_tempo != "":
            try:
                tempo = float(raw_tempo)
            except (TypeError, ValueError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "tempo must be a number."})
                return

        launch_res: dict[str, Any] | None = None
        launched = False
        if not ctx.osc.dry_run:
            ping = ctx.osc.ping(timeout=0.35)
            if not ping.get("reachable"):
                launch_res = launch_ableton_live(
                    ctx.osc,
                    repo_root=REPO_ROOT,
                    use_template=False,
                    wait_for_osc=True,
                )
                launched = bool(launch_res.get("launched"))
                if not launch_res.get("osc_reachable"):
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": bool(launch_res.get("ok")),
                            "launched": launched,
                            "osc_reachable": False,
                            "launch": launch_res,
                            "diagnostics": launch_res.get("diagnostics"),
                            "state": ctx.session.get_state(refresh_live=False),
                            "error": launch_res.get("error") or (launch_res.get("diagnostics") or {}).get("headline"),
                        },
                    )
                    return
        elif not allow_shadow:
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"ok": False, "error": "Bridge is running in dry-run mode."},
            )
            return

        try:
            sess_res = ctx.session.start_new_session(preset=preset, tempo=tempo, force_clear=force_clear)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        diag = diagnose_ableton_connection(ctx.osc, repo_root=REPO_ROOT)
        self._send_json(
            HTTPStatus.OK,
            {
                **sess_res,
                "launched": launched,
                "osc_reachable": bool(sess_res.get("live")),
                "launch": launch_res,
                "diagnostics": diag,
            },
        )

    def _handle_ableton_setup_rig(self, body: dict[str, Any]) -> None:
        mode = str(body.get("mode") or "setup").strip().lower()
        preset = str(body.get("preset") or "full_band").strip().lower()
        try:
            if mode == "preset":
                res = self.server.context.session.apply_preset(preset)
            else:
                res = self.server.context.session.setup_studio_tracks(preset=preset)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, res)

    def _handle_ableton_track(self, body: dict[str, Any]) -> None:
        try:
            res = self.server.context.session.update_track(body)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, res)

    def _handle_ableton_transport(self, body: dict[str, Any]) -> None:
        try:
            res = self.server.context.session.control_transport(body)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, res)

    def _handle_command(self, body: dict[str, Any]) -> None:
        utterance = str(body.get("utterance") or "")
        require_wake_word = bool(body.get("require_wake_word", False))
        execute_osc = bool(body.get("execute_osc", True))

        result = execute_command(
            utterance,
            self.server.context.osc,
            execute_osc=execute_osc,
            require_wake_word=require_wake_word,
            track_resolver=self.server.context.session.resolve_blueprint_indices,
        )
        self._apply_execution_to_session(result, execute_osc)
        self._send_json(HTTPStatus.OK, {"ok": True, **result})

    def _handle_ptt(self, body: dict[str, Any]) -> None:
        raw_b64 = body.get("wav_b64")
        mime_type = str(body.get("mime_type") or "audio/wav")
        require_wake_word = bool(body.get("require_wake_word", False))
        execute_osc = bool(body.get("execute_osc", True))
        fallback_raw = body.get("fallback_transcript")
        fallback_transcript = str(fallback_raw).strip() if isinstance(fallback_raw, str) else ""

        try:
            min_rms_dbfs = float(body.get("min_rms_dbfs", -32.0))
        except (TypeError, ValueError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "min_rms_dbfs must be a number."})
            return

        if not raw_b64:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Missing wav_b64 audio payload."})
            return

        try:
            wav_bytes = _decode_base64_payload(str(raw_b64))
        except (binascii.Error, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Invalid wav_b64 payload: {exc}"})
            return

        levels = compute_wav_levels(wav_bytes)
        if levels["rms_dbfs"] < min_rms_dbfs:
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "gated": True,
                    "levels": levels,
                    "summary": "Below close-talk RMS threshold",
                },
            )
            return

        stt_res = transcribe_audio_bytes(wav_bytes, mime_type=mime_type)
        if not stt_res.get("ok") and fallback_transcript:
            stt_res = {
                "ok": True,
                "text": fallback_transcript,
                "backend": "web-speech-fallback",
                "latency_ms": stt_res.get("latency_ms", 0),
                "error": None,
                "whisper_error": stt_res.get("error"),
            }

        if not stt_res.get("ok"):
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": False,
                    "gated": False,
                    "levels": levels,
                    "stt": stt_res,
                    "execution": None,
                    "error": stt_res.get("error") or "Speech transcription failed.",
                },
            )
            return

        transcript = str(stt_res.get("text") or "").strip()
        exec_res: dict[str, Any] | None = None
        if transcript:
            exec_res = execute_command(
                transcript,
                self.server.context.osc,
                execute_osc=execute_osc,
                require_wake_word=require_wake_word,
                track_resolver=self.server.context.session.resolve_blueprint_indices,
            )
            self._apply_execution_to_session(exec_res, execute_osc)

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "gated": False,
                "levels": levels,
                "stt": stt_res,
                "execution": exec_res,
            },
        )

    def _handle_drum_capture(self, body: dict[str, Any]) -> None:
        demo = bool(body.get("demo", False))
        execute_osc = bool(body.get("execute_osc", True))
        custom_notes = body.get("notes")

        try:
            bpm = float(body.get("bpm", 120.0))
            bars = int(body.get("bars", 2))
            default_drum_track = self.server.context.session.find_role_track_index("midi_drums", default=8)
            target_track = int(body.get("target_track", default_drum_track))
            clip_slot = int(body.get("clip_slot", 0))
        except (TypeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Invalid numeric parameter: {exc}"})
            return

        if isinstance(custom_notes, list):
            capture = notes_to_osc_clip(
                custom_notes,
                bpm=bpm,
                bars=bars,
                track_idx=target_track,
                clip_slot=clip_slot,
            )
        else:
            if demo:
                try:
                    wav_bytes = synthesize_test_beat_wav(bpm=bpm, bars=bars)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
            else:
                raw_b64 = body.get("wav_b64")
                if not raw_b64:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "Provide wav_b64, notes, or set demo=true."},
                    )
                    return
                try:
                    wav_bytes = _decode_base64_payload(str(raw_b64))
                except (binascii.Error, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Invalid wav_b64 payload: {exc}"})
                    return

            capture = wav_to_drum_notes(
                wav_bytes,
                bpm=bpm,
                bars=bars,
                track_idx=target_track,
                clip_slot=clip_slot,
            )

        osc_results: list[dict[str, Any]] = []
        if capture.get("ok") and execute_osc:
            for msg in capture.get("osc_messages", []):
                osc_results.append(self.server.context.osc.send(msg["address"], msg["args"]))
            self.server.context.session.apply_osc_actions(capture.get("osc_messages", []))

        status = HTTPStatus.OK if capture.get("ok") else HTTPStatus.BAD_REQUEST
        self._send_json(
            status,
            {
                **capture,
                "demo": demo,
                "target_track": target_track,
                "clip_slot": clip_slot,
                "execute_osc": execute_osc,
                "osc_results": osc_results,
            },
        )

    def _handle_ask(self, body: dict[str, Any]) -> None:
        query = str(body.get("query") or "").strip()
        if not query:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Query must not be empty."})
            return

        device_raw = body.get("device")
        device = str(device_raw).strip() if isinstance(device_raw, str) and device_raw.strip() else None
        if device == "all":
            device = None
        mode = str(body.get("mode") or "search").strip().lower()
        allow_llm = bool(body.get("allow_llm", True))

        try:
            from bridge.advisor import ask_studio_expert
        except ImportError as exc:
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {
                    "ok": False,
                    "error": f"Technical reference advisor module is unavailable: {exc}",
                },
            )
            return

        try:
            result = ask_studio_expert(
                query=query,
                device=device,
                mode=mode,
                allow_llm=allow_llm,
            )
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"Advisor query failed: {exc}"},
            )
            return

        self._send_json(HTTPStatus.OK, result)


def build_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    osc_host: str = "127.0.0.1",
    osc_port: int = 11000,
    osc_reply_port: int = 11001,
    dry_run: bool = False,
    web_dir: Path = DEFAULT_WEB_DIR,
) -> StudioHTTPServer:
    """Create a configured ``StudioHTTPServer`` instance without starting its loop."""
    osc_client = AbletonOSCClient(
        host=osc_host,
        port=osc_port,
        reply_port=osc_reply_port,
        dry_run=dry_run,
    )
    context = StudioBridgeContext(osc_client=osc_client, web_dir=web_dir)
    return StudioHTTPServer((host, port), StudioRequestHandler, context)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the unified studio-rig-ai local HTTP bridge and web console.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--osc-host", default="127.0.0.1", help="AbletonOSC host (default: 127.0.0.1)")
    parser.add_argument("--osc-port", type=int, default=11000, help="AbletonOSC UDP port (default: 11000)")
    parser.add_argument("--osc-reply-port", type=int, default=11001, help="AbletonOSC reply UDP port (default: 11001)")
    parser.add_argument("--dry-run", action="store_true", help="Do not transmit live UDP OSC packets")
    parser.add_argument("--web-dir", type=Path, default=DEFAULT_WEB_DIR, help="Static web root directory")
    args = parser.parse_args(argv)

    server = build_server(
        host=args.host,
        port=args.port,
        osc_host=args.osc_host,
        osc_port=args.osc_port,
        osc_reply_port=args.osc_reply_port,
        dry_run=args.dry_run,
        web_dir=args.web_dir,
    )
    actual_host, actual_port = server.server_address[:2]
    mode_tag = "DRY-RUN" if args.dry_run else "LIVE OSC"
    print(f"studio-rig-ai bridge listening on http://{actual_host}:{actual_port} ({mode_tag})")
    print(f"Serving static console from: {args.web_dir.resolve()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down studio-rig-ai bridge...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
