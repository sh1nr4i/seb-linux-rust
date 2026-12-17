#!/usr/bin/env python3
"""Interactive Local Python SEB Test Server with Full Browser UI, Screen Proctoring,
Live Video Proctoring Room, Camera/Mic Tester & SEB Server v1 API.

Zero external dependencies (Python 3 stdlib only).
Provides:
  - /               : Full interactive SEB Exam Test Portal (headers, JS API, favicon/title,
                      downloads + slow progress, inline PDF, upload sandbox, popups,
                      cookies/storage, clipboard, find-in-page, JS dialogs, error pages,
                      LIVE webcam + microphone tester, and 1-click .seb presets).
  - /admin          : Live SEB Server Admin Dashboard (inspect handshakes / --privacy-first,
                      live Screen Proctoring screenshot viewer + metadata, push
                      SEB_FORCE_LOCK_SCREEN / SCREEN_PROCTORING / JITSI_MEET Live Camera
                      Proctoring / SEB_RECONFIGURE_SETTINGS / SEB_QUIT, and Custom .seb Builder).
  - /proctor-cam/*  : Compact Live Video Proctoring camera room for SEB floating PiP window.
  - /proctoring/*   : Full SEB Screen Proctoring Service (SPS) mock (/oauth/token,
                      /seb-api/v1/session, /seb-api/v1/health, /seb-api/v1/session/*/screenshot).
  - /config/*.seb   : Dynamically generated .seb XML plists for every test scenario.
  - /sebapi/*       : Full SEB Server v1 API (discovery, OAuth, handshake, exam config,
                      ping + instruction queue, log collector).

Usage:
  python3 scripts/local_seb_server.py --port 8765
"""

import argparse
import base64
import datetime
import html
import http.server
import json
import os
import shutil
import stat
import struct
import sys
import threading
import time
import urllib.parse
import uuid
import zlib
from pathlib import Path


STATE_LOCK = threading.Lock()
SERVER_PORT = 8765
SANDBOX_DIR = Path("/tmp/seb-local-test-sandbox")
TOOLS_DIR = Path("/tmp/seb-local-test-tools")

STATE = {
    "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
    "handshakes": [],
    "pings": [],
    "logs": [],
    "page_requests": [],
    "proctoring_hits": [],
    "sps_sessions": [],
    "sps_frames_count": 0,
    "sps_latest_meta": None,
    "sps_latest_mime": "image/png",
    "sps_history_len": 0,
    "webrtc_sender": None,
    "webrtc_session_id": "",
    "webrtc_offer": None,
    "webrtc_answer": None,
    "webrtc_viewer_ice": [],
    "webrtc_sender_ice": [],
    "uploads": [],
    "instruction_queue": [],
    "active_tokens": {},
}
SPS_FRAMES = []  # Ring buffer of up to 120 (bytes, mime, meta_dict) tuples for timeline playback
MAX_SPS_FRAMES = 120


def now_str() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def make_png_icon(r: int, g: int, b: int, accent=(255, 255, 255)) -> bytes:
    """Create a crisp 16x16 PNG favicon with a distinct colored badge."""
    w, h = 16, 16
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            is_border = x in (0, w - 1) or y in (0, h - 1)
            is_cross = (6 <= x <= 9 and 3 <= y <= 12) or (3 <= x <= 12 and 6 <= y <= 9)
            if is_border:
                raw.extend((max(r - 40, 0), max(g - 40, 0), max(b - 40, 0), 255))
            elif is_cross:
                raw.extend((accent[0], accent[1], accent[2], 255))
            else:
                raw.extend((r, g, b, 255))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw)))
        + chunk(b"IEND", b"")
    )


def make_calc_icon_png() -> bytes:
    """Crisp 24x24 Calculator PNG icon matching SEB light palette."""
    w, h = 24, 24
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            if x in (2, 21) and 1 <= y <= 22 or y in (1, 22) and 2 <= x <= 21:
                raw.extend((90, 90, 90, 255))
            elif 3 <= x <= 20 and 2 <= y <= 21:
                if 4 <= x <= 19 and 3 <= y <= 7:
                    raw.extend((30, 144, 255, 255))
                elif y in (10, 11, 14, 15, 18, 19) and x in (5, 6, 7, 10, 11, 12, 15, 16, 17, 18):
                    if x >= 15 and y >= 14:
                        raw.extend((30, 144, 255, 255))
                    else:
                        raw.extend((105, 105, 105, 255))
                else:
                    raw.extend((240, 240, 240, 255))
            else:
                raw.extend((0, 0, 0, 0))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw)))
        + chunk(b"IEND", b"")
    )


ICONS = {
    "green": make_png_icon(24, 154, 72),
    "blue": make_png_icon(30, 120, 220),
    "orange": make_png_icon(230, 126, 34),
    "red": make_png_icon(205, 50, 50),
    "purple": make_png_icon(126, 63, 210),
    "calc": make_calc_icon_png(),
}


def make_minimal_pdf(lines: list[str]) -> bytes:
    """Generate a valid minimal PDF 1.4 document with exact xref byte offsets."""
    text_ops = ["BT", "/F1 14 Tf", "56 740 Td"]
    for idx, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            text_ops.append("0 -22 Td")
        text_ops.append(f"({escaped}) Tj")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def detect_external_calculator() -> tuple[str, str]:
    """Always use the custom frameless SEB Calculator helper (zero native OS GTK titlebar)."""
    helper = TOOLS_DIR / "seb_mini_calc.py"
    return helper.name, str(TOOLS_DIR)


def plist_val(val) -> str:
    if isinstance(val, bool):
        return "<true/>" if val else "<false/>"
    if isinstance(val, int):
        return f"<integer>{val}</integer>"
    if isinstance(val, float):
        return f"<real>{val}</real>"
    if isinstance(val, (bytes, bytearray)):
        b64 = base64.b64encode(bytes(val)).decode("ascii")
        return f"<data>{b64}</data>"
    if isinstance(val, str):
        return f"<string>{html.escape(val, quote=False)}</string>"
    if isinstance(val, list):
        inner = "".join(plist_val(v) for v in val)
        return f"<array>{inner}</array>"
    if isinstance(val, dict):
        inner = "".join(
            f"<key>{html.escape(str(k), quote=False)}</key>{plist_val(v)}"
            for k, v in val.items()
        )
        return f"<dict>{inner}</dict>"
    return "<string></string>"


def build_seb_plist(settings: dict) -> bytes:
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        f"{plist_val(settings)}\n"
        "</plist>\n"
    )
    return xml.encode("utf-8")


def base_url_for(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def preset_settings(name: str, port: int, query: dict | None = None) -> dict:
    base = base_url_for(port)
    calc_exe, calc_dir = detect_external_calculator()
    common = {
        "startURL": f"{base}/",
        "sebConfigPurpose": 0,
        "sendBrowserExamKey": True,
        "browserURLSalt": True,
        "enableBrowserWindowToolbar": True,
        "hideBrowserWindowToolbar": False,
        "showReloadButton": True,
        "browserWindowAllowReload": True,
        "allowBrowsingBackForward": True,
        "browserWindowAllowAddressBar": False,
        "browserWindowShowURL": 0,
        "browserWindowTitleSuffix": "UjianLokal",
        "allowFind": True,
        "enableZoomPage": True,
        "enableZoomText": True,
        "allowDeveloperConsole": True,
        "allowPrint": True,
        "allowDownloads": True,
        "openDownloads": True,
        "allowUploads": True,
        "allowPDFPlugIn": True,
        "allowPDFReaderToolbar": True,
        "allowVideoCapture": True,
        "browserMediaCaptureCamera": True,
        "allowAudioCapture": True,
        "browserMediaCaptureMicrophone": True,
        "allowCustomDownUploadLocation": True,
        "browserShowFileSystemElementPath": True,
        "downloadDirectoryOSX": str(SANDBOX_DIR),
        "showTaskBar": True,
        "taskBarHeight": 40,
        "showSideMenu": True,
        "showQRVerifyButton": True,
        "showReloadWarning": False,
        "allowQuit": True,
        "quitURLConfirm": False,
        "hashedQuitPassword": "",
        "enableLogging": False,
        "enableJavaScript": True,
        "blockPopUpWindows": False,
        "newBrowserWindowByLinkPolicy": 2,
        "newBrowserWindowByScriptPolicy": 2,
        "browserViewMode": 0,
        "mainBrowserWindowWidth": "100%",
        "mainBrowserWindowHeight": "100%",
        "mainBrowserWindowPositioning": 1,
        "browserWindowAllowMinimize": True,
    }

    if name == "standard":
        return common

    if name == "windowed":
        s = dict(common)
        s.update(
            {
                "browserWindowAllowAddressBar": True,
                "browserWindowShowURL": 3,  # Always
                "browserWindowTitleSuffix": "Windowed",
                "mainBrowserWindowWidth": "80%",
                "mainBrowserWindowHeight": "82%",
                "mainBrowserWindowPositioning": 1,  # Center
            }
        )
        return s

    if name == "sandbox":
        s = dict(common)
        s.update(
            {
                "allowCustomDownUploadLocation": False,
                "browserShowFileSystemElementPath": False,
                "browserWindowTitleSuffix": "Sandbox",
                "additionalResources": [
                    {
                        "active": True,
                        "autoOpen": True,
                        "identifier": "lampiran-rumus",
                        "title": "Lembar Rumus Matematika",
                        "url": f"{base}/subpage?color=orange&title=Lembar+Rumus+Matematika",
                        "showButton": True,
                    },
                    {
                        "active": True,
                        "autoOpen": False,
                        "identifier": "kalkulator-seb",
                        "title": "Kalkulator",
                        "url": f"{base}/calculator?seb_w=360&seb_h=450&seb_no_toolbar=1",
                        "iconData": ICONS["calc"],
                        "showButton": True,
                    },
                ],
                "permittedProcesses": [],
            }
        )
        return s

    if name == "proctoring":
        # Connect via SEB Server mode auto-selecting "exam-proctoring" so BOTH
        # Screen Proctoring AND live /admin instructions (Lock Screen, Live Camera PiP
        # JOIN/LEAVE, Mute/Unmute, SEB_QUIT) work immediately out of the box!
        return {
            "sebMode": 1,
            "sebServerURL": f"{base}/",
            "sebServerConfiguration": {
                "apiDiscovery": "/sebapi/v1/discovery",
                "clientName": "seb-local-client",
                "clientSecret": "seb-local-secret",
                "institution": "1",
                "exam": "exam-proctoring",
                "pingInterval": 2000,
            },
            "sebServerFallback": True,
            "startURL": f"{base}/",
            "allowQuit": True,
            "quitURLConfirm": False,
        }

    if name == "proctoring-exam":
        s = dict(common)
        s.update(
            {
                "browserWindowTitleSuffix": "Proctoring",
                "enableScreenProctoring": True,
                "showProctoringDisclaimer": True,
                "showProctoringViewButton": True,
                "screenProctoringServiceURL": f"{base}/proctoring",
                "screenProctoringClientId": "local-test-client",
                "screenProctoringClientSecret": "local-test-secret",
                "screenProctoringGroupId": "exam-group-1",
                "screenProctoringScreenshotMinInterval": 2000,
                "screenProctoringScreenshotMaxInterval": 5000,
                "screenProctoringImageDownscale": 1.0,
                "screenProctoringImageFormat": "png",
                "screenProctoringMetadataActiveAppEnabled": True,
                "screenProctoringMetadataURLEnabled": True,
                "screenProctoringMetadataWindowTitleEnabled": True,
            }
        )
        return s

    if name == "filter":
        s = dict(common)
        s.update(
            {
                "browserWindowShowURL": 1,  # LoadError
                "browserWindowTitleSuffix": "URLFilter",
                "URLFilterEnable": True,
                "URLFilterEnableContentFilter": False,
                "URLFilterRules": [
                    {
                        "action": 1,
                        "active": True,
                        "expression": f"127.0.0.1:{port}/*",
                        "regex": False,
                    }
                ],
            }
        )
        return s

    if name == "seb-server":
        return {
            "sebMode": 1,
            "sebServerURL": f"{base}/",
            "sebServerConfiguration": {
                "apiDiscovery": "/sebapi/v1/discovery",
                "clientName": "seb-local-client",
                "clientSecret": "seb-local-secret",
                "institution": "1",
                "exam": "",
                "pingInterval": 2500,
            },
            "sebServerFallback": True,
            "startURL": f"{base}/",
            "allowQuit": True,
            "quitURLConfirm": False,
        }

    if name == "custom" and query:
        s = dict(common)
        bool_keys = [
            "enableBrowserWindowToolbar",
            "hideBrowserWindowToolbar",
            "showReloadButton",
            "browserWindowAllowReload",
            "allowBrowsingBackForward",
            "browserWindowAllowAddressBar",
            "allowFind",
            "enableZoomPage",
            "enableZoomText",
            "allowDeveloperConsole",
            "allowPrint",
            "allowDownloads",
            "openDownloads",
            "allowUploads",
            "allowPDFPlugIn",
            "allowVideoCapture",
            "browserMediaCaptureCamera",
            "allowAudioCapture",
            "browserMediaCaptureMicrophone",
            "allowCustomDownUploadLocation",
            "browserShowFileSystemElementPath",
            "showTaskBar",
            "showSideMenu",
            "showQRVerifyButton",
            "enableJavaScript",
            "blockPopUpWindows",
            "showProctoringDisclaimer",
            "enableScreenProctoring",
            "browserWindowAllowMinimize",
            "sendBrowserExamKey",
            "browserURLSalt",
        ]
        for k in bool_keys:
            if k in query:
                val = query[k][0].lower() in ("1", "true", "on", "yes")
                s[k] = val
                if k == "browserMediaCaptureCamera":
                    s["allowVideoCapture"] = val
                elif k == "browserMediaCaptureMicrophone":
                    s["allowAudioCapture"] = val
        if "startURL" in query and query["startURL"][0].strip():
            s["startURL"] = query["startURL"][0].strip()
        if "browserWindowShowURL" in query:
            try:
                s["browserWindowShowURL"] = int(query["browserWindowShowURL"][0])
            except ValueError:
                pass
        if "browserWindowTitleSuffix" in query:
            s["browserWindowTitleSuffix"] = query["browserWindowTitleSuffix"][0]
        if "mainBrowserWindowWidth" in query and query["mainBrowserWindowWidth"][0].strip():
            s["mainBrowserWindowWidth"] = query["mainBrowserWindowWidth"][0].strip()
        if "mainBrowserWindowHeight" in query and query["mainBrowserWindowHeight"][0].strip():
            s["mainBrowserWindowHeight"] = query["mainBrowserWindowHeight"][0].strip()
        if "mainBrowserWindowPositioning" in query:
            try:
                s["mainBrowserWindowPositioning"] = int(query["mainBrowserWindowPositioning"][0])
            except ValueError:
                pass
        if "taskBarHeight" in query:
            try:
                s["taskBarHeight"] = max(24, min(80, int(query["taskBarHeight"][0])))
            except ValueError:
                pass
        if s.get("enableScreenProctoring"):
            s["screenProctoringServiceURL"] = f"{base}/proctoring"
            s["screenProctoringClientId"] = "local-test-client"
            s["screenProctoringClientSecret"] = "local-test-secret"
            s["screenProctoringGroupId"] = "exam-group-custom"
            s["screenProctoringScreenshotMinInterval"] = 2000
            s["screenProctoringScreenshotMaxInterval"] = 5000
        return s

    return common


def render_exam_portal(headers, port: int, path: str) -> bytes:
    ck = headers.get("X-SafeExamBrowser-ConfigKeyHash", "")
    bek = headers.get("X-SafeExamBrowser-RequestHash", "")
    ua = headers.get("User-Agent", "")
    lang = headers.get("Accept-Language", "")
    cookie = headers.get("Cookie", "")
    base = base_url_for(port)

    page = f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>Portal Uji SEB Lokal — Dashboard Interaktif</title>
  <link id="dyn-favicon" rel="icon" type="image/png" href="/favicon/green.png">
  <style>
    :root {{
      --bg: #f6f7f9;
      --card: #ffffff;
      --border: #d5d9e0;
      --ink: #1a202c;
      --muted: #5a6475;
      --accent: #1e6fd9;
      --ok: #15803d;
      --ok-bg: #dcfce7;
      --warn: #b45309;
      --warn-bg: #fef3c7;
      --err: #b91c1c;
      --err-bg: #fee2e2;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.45;
    }}
    header.hero {{
      background: #ffffff;
      border-bottom: 1px solid var(--border);
      padding: 16px 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}
    header.hero h1 {{ margin: 0; font-size: 20px; }}
    header.hero p {{ margin: 4px 0 0; font-size: 13px; color: var(--muted); }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      font-weight: 600;
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: #f1f5f9;
    }}
    .badge.ok {{ background: var(--ok-bg); color: var(--ok); border-color: #86efac; }}
    .badge.warn {{ background: var(--warn-bg); color: var(--warn); border-color: #fcd34d; }}
    .badge.err {{ background: var(--err-bg); color: var(--err); border-color: #fca5a5; }}
    main {{
      max-width: 1260px;
      margin: 18px auto 36px;
      padding: 0 20px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
      gap: 16px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .card.wide {{ grid-column: 1 / -1; }}
    .card h2 {{
      margin: 0;
      font-size: 15px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      border-bottom: 1px solid #edf0f4;
      padding-bottom: 8px;
    }}
    .card small, .muted {{ color: var(--muted); font-size: 12px; }}
    .row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    button, a.btn {{
      appearance: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 12px;
      border-radius: 6px;
      border: 1px solid #b8c2d1;
      background: #f8fafc;
      color: var(--ink);
      font-size: 13px;
      font-weight: 500;
      text-decoration: none;
      cursor: pointer;
    }}
    button:hover, a.btn:hover {{ background: #e9eff7; border-color: #8fa3bf; }}
    button.primary, a.btn.primary {{
      background: var(--accent);
      color: #ffffff;
      border-color: #1659b3;
    }}
    button.primary:hover, a.btn.primary:hover {{ background: #1659b3; }}
    button.danger, a.btn.danger {{
      background: #fff5f5;
      color: var(--err);
      border-color: #fca5a5;
    }}
    input[type="text"], textarea {{
      width: 100%;
      padding: 7px 10px;
      border: 1px solid #c5cdd9;
      border-radius: 6px;
      font-size: 13px;
      font-family: inherit;
    }}
    pre, code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 12px;
    }}
    pre {{
      margin: 0;
      padding: 10px;
      background: #f3f5f8;
      border: 1px solid #e2e7ef;
      border-radius: 6px;
      overflow-x: auto;
      white-space: pre-wrap;
      word-break: break-all;
    }}
    .kv {{ display: grid; grid-template-columns: 155px 1fr; gap: 6px 10px; font-size: 12.5px; }}
    .kv b {{ color: var(--muted); font-weight: 600; }}
    .out-box {{
      min-height: 36px;
      padding: 8px 10px;
      background: #f8fafc;
      border: 1px dashed #cbd5e1;
      border-radius: 6px;
      font-size: 12.5px;
    }}
    .dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
    .media-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: start; }}
    video#cam-preview, canvas#cam-snap {{
      width: 100%;
      max-height: 220px;
      background: #111827;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      object-fit: cover;
    }}
    progress#mic-meter {{ width: 100%; height: 14px; }}
  </style>
</head>
<body>
  <header class="hero">
    <div>
      <h1>Portal Uji SEB Lokal</h1>
      <p>Server: <code>{html.escape(base)}</code> &middot; Path: <code>{html.escape(path)}</code> &middot; Buka <a href="/admin" target="_blank">/admin</a> di browser biasa untuk Control Panel, Live Screen Proctoring Viewer &amp; Custom .seb Builder</p>
    </div>
    <div class="row">
      <span id="seb-js-badge" class="badge warn">Mengecek JS API...</span>
      <span id="hdr-match-badge" class="badge warn">Mengecek Header...</span>
      <a class="btn" href="/admin" target="_blank">Buka Admin Panel</a>
    </div>
  </header>

  <main>
    <!-- 1. SEB Header & JS API Inspector -->
    <section class="card wide">
      <h2>
        <span>1. SEB Headers &amp; <code>window.SafeExamBrowser</code> Inspector</span>
        <button onclick="refreshJsApi()">Refresh &amp; updateKeys()</button>
      </h2>
      <div class="kv">
        <b>X-SEB-ConfigKeyHash</b><code id="srv-ck">{html.escape(ck or "(tidak dikirim)")}</code>
        <b>X-SEB-RequestHash</b><code id="srv-bek">{html.escape(bek or "(tidak dikirim)")}</code>
        <b>User-Agent</b><code>{html.escape(ua)}</code>
        <b>Accept-Language</b><code>{html.escape(lang or "(kosong)")}</code>
        <b>Cookie Request</b><code>{html.escape(cookie or "(belum ada cookie)")}</code>
      </div>
      <pre id="js-api-out">Memuat window.SafeExamBrowser...</pre>
    </section>

    <!-- 2. Live Reconfigure .seb Presets -->
    <section class="card wide">
      <h2>
        <span>2. Uji Rekonfigurasi Live (Klik <code>.seb</code> Preset Langsung dari SEB)</span>
        <small>Setiap klik memuat ulang sesi SEB dengan flag yang berbeda</small>
      </h2>
      <div class="row">
        <a class="btn primary" href="/config/standard.seb">Standard Exam (Full Toolbar + Kamera/Mic + Menu ☰)</a>
        <a class="btn" href="/config/windowed.seb">Windowed 80%×82% + Address Bar + UrlPolicy Always</a>
        <a class="btn" href="/config/sandbox.seb">Upload Sandbox + Additional Resource + Kalkulator App</a>
        <a class="btn" href="/config/proctoring.seb">Proctoring Disclaimer + Screen Proctoring Live</a>
        <a class="btn" href="/config/filter.seb">URL Filter Ketat + UrlPolicy LoadError</a>
        <a class="btn" href="/config/seb-server.seb">Mode SEB Server Penuh (Exam Picker + Live Video Proctoring)</a>
      </div>
    </section>

    <!-- 3. Live Camera, Microphone & Proctoring Tester -->
    <section class="card wide">
      <h2>
        <span>3. Uji Kamera &amp; Mikrofon Live (<code>getUserMedia</code> + Snapshot)</span>
        <span id="cam-status-badge" class="badge">Belum aktif</span>
      </h2>
      <small>Izin kamera &amp; mikrofon sudah diaktifkan di preset <code>standard.seb</code> &amp; <code>proctoring.seb</code>. Untuk <b>Live Video Proctoring PiP</b>, sambungkan ke <code>seb-server.seb</code> lalu klik <b>Live Video Proctoring JOIN</b> di <code>/admin</code>.</small>
      <div class="row">
        <button class="primary" onclick="startCamera(true, true)">Nyalakan Kamera + Mic</button>
        <button onclick="startCamera(true, false)">Kamera Saja</button>
        <button onclick="startCamera(false, true)">Mic Saja</button>
        <button onclick="takeSnapshot()">Ambil Snapshot</button>
        <button class="danger" onclick="stopCamera()">Matikan</button>
        <button onclick="testMediaDevices()">Daftar Perangkat</button>
        <button onclick="testFetchHeaders()">Uji Fetch Headers</button>
      </div>
      <div class="media-grid">
        <div>
          <small>Preview Kamera Live:</small>
          <video id="cam-preview" autoplay muted playsinline></video>
          <small>Level Mikrofon:</small>
          <progress id="mic-meter" value="0" max="100"></progress>
        </div>
        <div>
          <small>Snapshot / Log Perangkat &amp; Header:</small>
          <canvas id="cam-snap" width="320" height="180" style="display:none;"></canvas>
          <pre id="fetch-out">Klik "Nyalakan Kamera + Mic" atau "Daftar Perangkat" untuk menguji.</pre>
        </div>
      </div>
    </section>

    <!-- 4. Title Bar & Favicon Live Tester -->
    <section class="card">
      <h2><span>4. Title Bar Pojok Kiri &amp; Favicon</span></h2>
      <small>Ikon &amp; judul di pojok kiri title bar 26px berubah real-time tanpa teks duplikat di samping Refresh.</small>
      <div class="row">
        <input id="custom-title" type="text" value="Ujian Matematika — Soal 1/20" placeholder="Ketik judul baru...">
        <button class="primary" onclick="applyTitle()">Ubah Judul</button>
      </div>
      <div class="row">
        <button onclick="setFavicon('green')"><span class="dot" style="background:#189a48"></span>Hijau</button>
        <button onclick="setFavicon('blue')"><span class="dot" style="background:#1e78dc"></span>Biru</button>
        <button onclick="setFavicon('orange')"><span class="dot" style="background:#e67e22"></span>Oranye</button>
        <button onclick="setFavicon('red')"><span class="dot" style="background:#cd3232"></span>Merah</button>
        <button onclick="setFavicon('purple')"><span class="dot" style="background:#7e3fd2"></span>Ungu</button>
      </div>
    </section>

    <!-- 5. Downloads & Inline PDF Viewer -->
    <section class="card">
      <h2><span>5. Downloads Popup (↓) &amp; Inline PDF Viewer</span></h2>
      <small>Unduh cepat, unduh lambat 4 detik (lihat progress bar &amp; uji batal ×), atau buka PDF inline (dilengkapi tombol Back).</small>
      <div class="row">
        <a class="btn primary" href="/download/materi-ujian.txt">Unduh Cepat (.txt)</a>
        <a class="btn" href="/download/slow?sec=4">Unduh Bertahap (4 detik)</a>
        <a class="btn" href="/files/contoh-soal.pdf">Buka PDF Inline</a>
        <a class="btn" href="/files/contoh-soal.pdf" target="_blank">Buka PDF di Jendela Baru</a>
      </div>
    </section>

    <!-- 6. Upload / Sandboxed FileSystemDialog -->
    <section class="card">
      <h2><span>6. Upload &amp; Sandboxed FileSystemDialog</span></h2>
      <small>Uji di preset <b>Standard</b> (bebas navigasi) vs preset <b>Sandbox</b> (Home/Downloads// tersembunyi, ↑ Up terkunci, path disembunyikan).</small>
      <form id="upload-form" method="post" action="/upload" enctype="multipart/form-data">
        <div class="row"><input type="file" name="file" id="file-single"></div>
        <div class="row" style="margin-top:6px"><input type="file" name="files" id="file-multi" multiple accept=".pdf,.txt"></div>
        <div class="row" style="margin-top:8px">
          <button type="submit" class="primary">Kirim Upload ke Server</button>
          <span id="upload-status" class="muted"></span>
        </div>
      </form>
    </section>

    <!-- 7. Sub-Window, Popup & Window Switcher -->
    <section class="card">
      <h2><span>7. Multi-Window, Popup &amp; Alt+Tab Internal</span></h2>
      <small>Buka beberapa jendela untuk menguji Alt+Tab internal, Action Center, Aero Snap, dan Maximize/Restore.</small>
      <div class="row">
        <a class="btn primary" href="/subpage?color=blue&title=Jendela+Referensi+A" target="_blank">Buka Window Biru</a>
        <a class="btn" href="/subpage?color=orange&title=Jendela+Lampiran+B" target="_blank">Buka Window Oranye</a>
        <button onclick="openScriptPopup()">window.open() Popup</button>
        <a class="btn" href="/subpage?color=purple&title=Halaman+Navigasi+Sama">Navigasi Window Ini (Back/Forward)</a>
      </div>
    </section>

    <!-- 8. Error Pages & URL Filter -->
    <section class="card">
      <h2><span>8. Load Error Page (1-Klik Kembali) &amp; URL Filter</span></h2>
      <small>Tombol <code>← Kembali</code> di halaman error &amp; tombol <code>&lt;</code> toolbar sekarang langsung kembali dalam 1 klik.</small>
      <div class="row">
        <a class="btn danger" href="http://127.0.0.1:1/port-tertutup">Simulasi Connection Refused</a>
        <a class="btn danger" href="/error/500">HTTP 500 Server Error</a>
        <a class="btn" href="/error/404">HTTP 404 Not Found</a>
        <a class="btn" href="https://example.org/" target="_blank">Link Eksternal (Uji URL Filter)</a>
      </div>
    </section>

    <!-- 9. Cookies, Storage, Clipboard, JS Dialogs & Find -->
    <section class="card wide">
      <h2><span>9. Cookies, LocalStorage, Clipboard, JS Dialogs, Print &amp; Find-in-Page</span></h2>
      <div class="row">
        <button onclick="testCookies()">Set &amp; Cek Cookie</button>
        <button onclick="testStorage()">Set &amp; Cek localStorage</button>
        <button onclick="testClipboard()">Salin Teks Uji</button>
        <button onclick="alert('Halo dari JavaScript alert() di SEB!')">alert()</button>
        <button onclick="runConfirm()">confirm()</button>
        <button onclick="runPrompt()">prompt()</button>
        <button onclick="window.print()">window.print()</button>
        <select id="seb-select-test" onchange="document.getElementById('storage-out').textContent='Dropdown dipilih: '+this.value" style="padding:6px 10px;border:1px solid #888;background:#fff;color:#111;">
          <option value="Pilihan A — Matematika">Pilihan A — Matematika</option>
          <option value="Pilihan B — Fisika">Pilihan B — Fisika</option>
          <option value="Pilihan C — Informatika">Pilihan C — Informatika</option>
          <option value="Pilihan D — Statistika">Pilihan D — Statistika</option>
        </select>
        <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;">
          Warna: <input id="seb-color-test" type="color" value="#1e90ff" oninput="document.getElementById('storage-out').textContent='Warna dipilih: '+this.value" />
        </label>
      </div>
      <textarea id="clip-area" rows="2" placeholder="Coba Ctrl+C dan Ctrl+V di sini (ClipboardPolicy::Allow)...">Teks contoh ujian lokal untuk uji salin-tempel SEB.</textarea>
      <div id="storage-out" class="out-box">Hasil cookie / storage / confirm() / prompt() akan tampil di sini.</div>
      <small>Kata kunci untuk uji <b>Menu ☰ &rarr; Cari di Halaman</b> (<code>Ctrl+F</code>): <b>SEB_FIND_TARGET</b>, matematika, <b>SEB_FIND_TARGET</b>, fisika, <b>SEB_FIND_TARGET</b>.</small>
    </section>
  </main>

  <script>
    const SERVER_CK = {json.dumps(ck)};
    let activeStream = null;
    let micRaf = null;
    let audioCtx = null;

    function setBadge(id, cls, text) {{
      const el = document.getElementById(id);
      el.className = "badge " + cls;
      el.textContent = text;
    }}

    function inspectJsApi() {{
      const seb = window.SafeExamBrowser;
      if (!seb) {{
        setBadge("seb-js-badge", "warn", "Browser Biasa (Bukan SEB)");
        setBadge("hdr-match-badge", "warn", "Header SEB: Tidak ada");
        document.getElementById("js-api-out").textContent = "window.SafeExamBrowser tidak terdeteksi.";
        return;
      }}
      setBadge("seb-js-badge", "ok", "SEB JS API Aktif (" + (seb.version || "unknown") + ")");
      const info = {{
        version: seb.version,
        configKey: seb.security ? seb.security.configKey : null,
        browserExamKey: seb.security ? seb.security.browserExamKey : null,
        hasUpdateKeys: !!(seb.security && typeof seb.security.updateKeys === "function"),
        isSecureContext: window.isSecureContext,
        hasMediaDevices: !!navigator.mediaDevices
      }};
      document.getElementById("js-api-out").textContent = JSON.stringify(info, null, 2);

      if (SERVER_CK && info.configKey && SERVER_CK.toLowerCase() === info.configKey.toLowerCase()) {{
        setBadge("hdr-match-badge", "ok", "ConfigKeyHash COCOK 100%");
      }} else if (SERVER_CK) {{
        setBadge("hdr-match-badge", "err", "ConfigKeyHash BERBEDA");
      }} else {{
        setBadge("hdr-match-badge", "warn", "Header CK/BEK tidak aktif");
      }}
    }}

    function refreshJsApi() {{
      if (window.SafeExamBrowser && window.SafeExamBrowser.security && window.SafeExamBrowser.security.updateKeys) {{
        window.SafeExamBrowser.security.updateKeys(function() {{ inspectJsApi(); }});
      }} else {{
        inspectJsApi();
      }}
    }}

    function stopCamera() {{
      if (micRaf) {{ cancelAnimationFrame(micRaf); micRaf = null; }}
      if (audioCtx) {{ try {{ audioCtx.close(); }} catch (e) {{}} audioCtx = null; }}
      if (activeStream) {{
        activeStream.getTracks().forEach(t => t.stop());
        activeStream = null;
      }}
      const v = document.getElementById("cam-preview");
      v.srcObject = null;
      document.getElementById("mic-meter").value = 0;
      setBadge("cam-status-badge", "", "Dimatikan");
    }}

    async function startCamera(wantVideo, wantAudio) {{
      stopCamera();
      const out = document.getElementById("fetch-out");
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
        setBadge("cam-status-badge", "err", "mediaDevices tidak tersedia");
        out.textContent = "navigator.mediaDevices.getUserMedia tidak tersedia (isSecureContext=" + window.isSecureContext + "). Pastikan izin kamera/mic aktif di config .seb.";
        return;
      }}
      setBadge("cam-status-badge", "warn", "Meminta izin...");
      try {{
        let stream;
        try {{
          stream = await navigator.mediaDevices.getUserMedia({{ video: wantVideo, audio: wantAudio }});
        }} catch (firstErr) {{
          if (wantVideo && wantAudio) {{
            // Fallback to video-only if no microphone is present
            stream = await navigator.mediaDevices.getUserMedia({{ video: true, audio: false }});
          }} else {{
            throw firstErr;
          }}
        }}
        activeStream = stream;
        const v = document.getElementById("cam-preview");
        v.srcObject = stream;
        const tracks = stream.getTracks().map(t => t.kind + ":" + (t.label || "ok"));
        setBadge("cam-status-badge", "ok", "Aktif (" + tracks.join(", ") + ")");
        out.textContent = "Stream aktif: " + JSON.stringify(tracks, null, 2);

        if (stream.getAudioTracks().length > 0 && (window.AudioContext || window.webkitAudioContext)) {{
          const AC = window.AudioContext || window.webkitAudioContext;
          audioCtx = new AC();
          const src = audioCtx.createMediaStreamSource(stream);
          const analyser = audioCtx.createAnalyser();
          analyser.fftSize = 256;
          src.connect(analyser);
          const buf = new Uint8Array(analyser.frequencyBinCount);
          const meter = document.getElementById("mic-meter");
          const tick = () => {{
            if (!audioCtx) return;
            analyser.getByteTimeDomainData(buf);
            let sum = 0;
            for (let i = 0; i < buf.length; i++) {{
              const d = (buf[i] - 128) / 128;
              sum += d * d;
            }}
            const rms = Math.sqrt(sum / buf.length);
            meter.value = Math.min(100, Math.round(rms * 260));
            micRaf = requestAnimationFrame(tick);
          }};
          tick();
        }}
      }} catch (e) {{
        setBadge("cam-status-badge", "err", "Gagal: " + (e.name || e));
        out.textContent = "getUserMedia gagal: " + e + "\\n(Periksa apakah allowVideoCapture / browserMediaCaptureCamera aktif & kamera tidak dipakai aplikasi lain.)";
      }}
    }}

    function takeSnapshot() {{
      const v = document.getElementById("cam-preview");
      const c = document.getElementById("cam-snap");
      if (!activeStream || v.videoWidth === 0) {{
        document.getElementById("fetch-out").textContent = "Nyalakan kamera terlebih dahulu sebelum mengambil snapshot.";
        return;
      }}
      c.width = v.videoWidth;
      c.height = v.videoHeight;
      c.getContext("2d").drawImage(v, 0, 0);
      c.style.display = "block";
      document.getElementById("fetch-out").textContent = "Snapshot diambil: " + c.width + "x" + c.height + " px.";
    }}

    function applyTitle() {{
      const t = document.getElementById("custom-title").value.trim();
      if (t) document.title = t;
    }}

    function setFavicon(color) {{
      const old = document.getElementById("dyn-favicon");
      const link = document.createElement("link");
      link.id = "dyn-favicon";
      link.rel = "icon";
      link.type = "image/png";
      link.href = "/favicon/" + color + ".png?t=" + Date.now();
      if (old) old.remove();
      document.head.appendChild(link);
    }}

    function openScriptPopup() {{
      window.open("/subpage?color=red&title=Popup+JavaScript", "seb_popup_" + Date.now(), "width=640,height=480");
    }}

    function testCookies() {{
      const v = "val_" + Date.now();
      document.cookie = "SebLocalTest=" + v + "; path=/; SameSite=Lax";
      document.getElementById("storage-out").textContent = "navigator.cookieEnabled=" + navigator.cookieEnabled + " | document.cookie=" + document.cookie;
    }}

    function testStorage() {{
      try {{
        const v = "stored_" + new Date().toLocaleTimeString();
        localStorage.setItem("seb_local_test", v);
        sessionStorage.setItem("seb_session_test", v);
        document.getElementById("storage-out").textContent =
          "localStorage=" + localStorage.getItem("seb_local_test") +
          " | sessionStorage=" + sessionStorage.getItem("seb_session_test");
      }} catch (e) {{
        document.getElementById("storage-out").textContent = "Storage error: " + e;
      }}
    }}

    async function testClipboard() {{
      const txt = document.getElementById("clip-area").value;
      try {{
        await navigator.clipboard.writeText(txt);
        document.getElementById("storage-out").textContent = "Berhasil menyalin ke clipboard via navigator.clipboard.writeText().";
      }} catch (e) {{
        document.getElementById("clip-area").select();
        document.execCommand("copy");
        document.getElementById("storage-out").textContent = "Disalin via execCommand('copy') (" + e + ").";
      }}
    }}

    function runConfirm() {{
      const ok = confirm("Apakah dialog konfirmasi SEB tampil dengan benar?");
      document.getElementById("storage-out").textContent = "confirm() -> " + ok;
    }}

    function runPrompt() {{
      const ans = prompt("Masukkan jawaban singkat uji prompt():", "42");
      document.getElementById("storage-out").textContent = "prompt() -> " + JSON.stringify(ans);
    }}

    async function testFetchHeaders() {{
      try {{
        const r = await fetch("/api/echo-headers");
        const data = await r.json();
        document.getElementById("fetch-out").textContent = JSON.stringify(data, null, 2);
      }} catch (e) {{
        document.getElementById("fetch-out").textContent = "Fetch error: " + e;
      }}
    }}

    async function testMediaDevices() {{
      if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) {{
        document.getElementById("fetch-out").textContent = "navigator.mediaDevices tidak tersedia (isSecureContext=" + window.isSecureContext + ").";
        return;
      }}
      try {{
        const devs = await navigator.mediaDevices.enumerateDevices();
        document.getElementById("fetch-out").textContent = JSON.stringify(
          devs.map(d => ({{ kind: d.kind, label: d.label || "(belum diberi izin/hidden)" }})), null, 2
        );
      }} catch (e) {{
        document.getElementById("fetch-out").textContent = "MediaDevices error: " + e;
      }}
    }}

    document.getElementById("upload-form").addEventListener("submit", async (e) => {{
      e.preventDefault();
      const fd = new FormData(e.target);
      const status = document.getElementById("upload-status");
      status.textContent = "Mengunggah...";
      try {{
        const r = await fetch("/upload", {{ method: "POST", body: fd }});
        const j = await r.json();
        status.textContent = "Sukses: " + j.received_bytes + " byte diterima server.";
      }} catch (err) {{
        status.textContent = "Gagal: " + err;
      }}
    }});

    inspectJsApi();
  </script>
</body>
</html>
"""
    return page.encode("utf-8")


def render_proctor_cam_room(room: str) -> bytes:
    safe_room = html.escape(room or "local-room")
    return f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>Live Video Proctoring — {safe_room}</title>
  <style>
    html, body {{
      margin: 0;
      padding: 0;
      width: 100%;
      height: 100%;
      background: #0f172a;
      color: #f8fafc;
      font-family: system-ui, -apple-system, sans-serif;
      overflow: hidden;
    }}
    .wrap {{
      position: relative;
      width: 100%;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    video {{
      width: 100%;
      height: 100%;
      object-fit: cover;
    }}
    /* Pojok atas kiri: hanya ikon merah */
    .rec-dot {{
      position: absolute;
      top: 10px;
      left: 10px;
      width: 11px;
      height: 11px;
      border-radius: 50%;
      background: #ef4444;
      box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.35), 0 1px 3px rgba(0, 0, 0, 0.6);
      animation: pulse 1.6s ease-in-out infinite;
    }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.65; transform: scale(0.9); }}
    }}
    /* Pojok atas kanan: container terpisah + nama */
    .name-badge {{
      position: absolute;
      top: 8px;
      right: 8px;
      max-width: 68%;
      padding: 3px 8px;
      border-radius: 6px;
      background: rgba(15, 23, 42, 0.72);
      border: 1px solid rgba(255, 255, 255, 0.14);
      font-size: 11px;
      font-weight: 500;
      color: #f8fafc;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      backdrop-filter: blur(4px);
    }}
    /* Pojok bawah kiri: hanya ikon kamera & mikrofon */
    .status-icons {{
      position: absolute;
      bottom: 8px;
      left: 8px;
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .ico-pill {{
      width: 24px;
      height: 24px;
      border-radius: 6px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: rgba(15, 23, 42, 0.72);
      border: 1px solid rgba(255, 255, 255, 0.14);
      color: #f8fafc;
    }}
    .ico-pill.muted {{
      background: rgba(185, 28, 28, 0.82);
      border-color: rgba(252, 165, 165, 0.45);
      color: #ffffff;
    }}
    .ico-pill svg {{
      width: 14px;
      height: 14px;
      display: block;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <video id="v" autoplay muted playsinline></video>
    <span class="rec-dot" title="Live Proctoring"></span>
    <div class="name-badge" title="{safe_room}">{safe_room}</div>
    <div class="status-icons">
      <span id="ico-cam" class="ico-pill" title="Kamera"></span>
      <span id="ico-mic" class="ico-pill" title="Mikrofon"></span>
    </div>
  </div>
  <canvas id="c" width="320" height="240" style="display:none;"></canvas>
  <script>
    (async () => {{
      const icoCam = document.getElementById("ico-cam");
      const icoMic = document.getElementById("ico-mic");
      const v = document.getElementById("v");
      const c = document.getElementById("c");
      const ctx = c.getContext("2d");
      let wantVideo = !(location.hash || "").includes("startWithVideoMuted=true");
      let wantAudio = !(location.hash || "").includes("startWithAudioMuted=true");
      const room = {json.dumps(room or "local-room")};
      let micLevel = 0;

      const SVG_CAM_ON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>';
      const SVG_CAM_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 16v1a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2m5.66 0H14a2 2 0 0 1 2 2v3.34l1 1L23 7v10"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
      const SVG_MIC_ON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>';
      const SVG_MIC_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="1" y1="1" x2="23" y2="23"/><path d="M9 9v3a3 3 0 0 0 5.12 2.12M15 9.34V4a3 3 0 0 0-5.94-.6"/><path d="M17 16.95A7 7 0 0 1 5 12v-2m14 0v2a7 7 0 0 1-.11 1.23"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>';

      const renderIcons = (camOn, micOn) => {{
        icoCam.innerHTML = camOn ? SVG_CAM_ON : SVG_CAM_OFF;
        icoCam.className = camOn ? "ico-pill" : "ico-pill muted";
        icoCam.title = camOn ? "Kamera aktif" : "Kamera nonaktif";
        icoMic.innerHTML = micOn ? SVG_MIC_ON : SVG_MIC_OFF;
        icoMic.className = micOn ? "ico-pill" : "ico-pill muted";
        icoMic.title = micOn ? "Mikrofon aktif" : "Mikrofon dibisukan";
      }};
      renderIcons(false, false);

      const senderId = "sender-" + Math.random().toString(36).slice(2, 10);
      const isDemo = new URLSearchParams(location.search).get("demo") === "1";
      let activeStream = null;
      let pc = null;
      let currentSessionId = "";
      let seenViewerIce = 0;

      const reportStatus = (videoState, audioState, note) => {{
        fetch("/api/webrtc/sender-ready", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            sender_id: senderId,
            room,
            video: videoState,
            audio: audioState,
            mic_level: micLevel,
            note: note || ""
          }})
        }}).catch(() => {{}});
      }};

      const createDemoStream = () => {{
        c.width = 320;
        c.height = 240;
        let t = 0;
        setInterval(() => {{
          t += 1;
          ctx.fillStyle = "#0f172a";
          ctx.fillRect(0, 0, 320, 240);
          ctx.fillStyle = "#1e90ff";
          ctx.fillRect(20 + ((t * 4) % 220), 90, 60, 60);
          ctx.fillStyle = "#f8fafc";
          ctx.font = "bold 14px sans-serif";
          ctx.fillText("WebRTC Demo Stream #" + t, 20, 44);
        }}, 45);
        return c.captureStream(20);
      }};

      const startWebRtcAnswer = async (sessionId, offer) => {{
        if (pc) {{
          try {{ pc.close(); }} catch (e) {{}}
          pc = null;
        }}
        currentSessionId = sessionId;
        seenViewerIce = 0;
        pc = new RTCPeerConnection({{ iceServers: [] }});
        if (activeStream) {{
          activeStream.getTracks().forEach(track => pc.addTrack(track, activeStream));
        }}
        pc.onicecandidate = (ev) => {{
          if (ev.candidate) {{
            fetch("/api/webrtc/ice", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json" }},
              body: JSON.stringify({{
                role: "sender",
                session_id: sessionId,
                candidate: ev.candidate.toJSON()
              }})
            }}).catch(() => {{}});
          }}
        }};
        await pc.setRemoteDescription(new RTCSessionDescription(offer));
        const answer = await pc.createAnswer();
        await pc.setLocalDescription(answer);
        await fetch("/api/webrtc/answer", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            session_id: sessionId,
            sdp: pc.localDescription.toJSON()
          }})
        }});
      }};

      // Poll WebRTC signaling from /admin viewer (offer + viewer ICE candidates)
      setInterval(async () => {{
        try {{
          const r = await fetch("/api/webrtc/poll?role=sender&sender_id=" + encodeURIComponent(senderId));
          const sig = await r.json();
          if (sig.offer && sig.session_id && sig.session_id !== currentSessionId && activeStream) {{
            await startWebRtcAnswer(sig.session_id, sig.offer);
          }}
          if (pc && sig.session_id === currentSessionId && Array.isArray(sig.viewer_ice)) {{
            while (seenViewerIce < sig.viewer_ice.length) {{
              const cand = sig.viewer_ice[seenViewerIce++];
              try {{ await pc.addIceCandidate(new RTCIceCandidate(cand)); }} catch (e) {{}}
            }}
          }}
        }} catch (e) {{}}
      }}, 450);

      try {{
        let stream = null;
        if (isDemo && typeof c.captureStream === "function") {{
          stream = createDemoStream();
        }} else {{
          try {{
            stream = await navigator.mediaDevices.getUserMedia({{
              video: {{ width: {{ ideal: 640 }}, height: {{ ideal: 360 }}, frameRate: {{ ideal: 24 }} }},
              audio: true
            }});
          }} catch (e1) {{
            try {{
              stream = await navigator.mediaDevices.getUserMedia({{ video: true, audio: false }});
            }} catch (e2) {{
              stream = await navigator.mediaDevices.getUserMedia({{ video: false, audio: true }});
            }}
          }}
        }}
        activeStream = stream;
        v.srcObject = stream;
        let hasAudio = wantAudio && stream.getAudioTracks().length > 0;
        const applyFlags = () => {{
          const h = location.hash || "";
          wantVideo = !h.includes("startWithVideoMuted=true");
          wantAudio = !h.includes("startWithAudioMuted=true");
          stream.getVideoTracks().forEach(t => t.enabled = wantVideo);
          stream.getAudioTracks().forEach(t => t.enabled = wantAudio);
          const camOn = wantVideo && stream.getVideoTracks().length > 0;
          hasAudio = wantAudio && stream.getAudioTracks().length > 0;
          renderIcons(camOn, hasAudio);
          reportStatus(
            camOn ? "ON" : (stream.getVideoTracks().length ? "MUTED" : "UNAVAILABLE"),
            hasAudio ? "ON" : (stream.getAudioTracks().length ? "MUTED" : "UNAVAILABLE"),
            ""
          );
        }};
        applyFlags();
        window.addEventListener("hashchange", applyFlags);

        // Live mic level meter via Web Audio API (lightweight telemetry only; audio itself flows over WebRTC!)
        if (stream.getAudioTracks().length > 0 && (window.AudioContext || window.webkitAudioContext)) {{
          try {{
            const AC = window.AudioContext || window.webkitAudioContext;
            const ac = new AC();
            const src = ac.createMediaStreamSource(stream);
            const an = ac.createAnalyser();
            an.fftSize = 256;
            src.connect(an);
            const buf = new Uint8Array(an.frequencyBinCount);
            const meterTick = () => {{
              if (!hasAudio) {{ micLevel = 0; }} else {{
                an.getByteTimeDomainData(buf);
                let sum = 0;
                for (let i = 0; i < buf.length; i++) {{
                  const d = (buf[i] - 128) / 128;
                  sum += d * d;
                }}
                micLevel = Math.min(100, Math.round(Math.sqrt(sum / buf.length) * 280));
              }}
              requestAnimationFrame(meterTick);
            }};
            meterTick();
          }} catch (e) {{}}
        }}

        // Periodic heartbeat with mic level
        setInterval(() => {{
          const camOn = wantVideo && stream.getVideoTracks().length > 0;
          const micOn = wantAudio && stream.getAudioTracks().length > 0;
          reportStatus(
            camOn ? "ON" : (stream.getVideoTracks().length ? "MUTED" : "UNAVAILABLE"),
            micOn ? "ON" : (stream.getAudioTracks().length ? "MUTED" : "UNAVAILABLE"),
            ""
          );
        }}, 1200);
      }} catch (e) {{
        renderIcons(false, false);
        reportStatus("UNAVAILABLE", "UNAVAILABLE", "Kamera/Mic dimatikan atau tidak tersedia (" + (e.name || e) + ")");
      }}
    }})();
  </script>
</body>
</html>
""".encode("utf-8")


def render_calculator_html() -> bytes:
    """Clean native in-SEB Calculator (zero external GTK window, full Keyboard & Numpad, zero hints)."""
    body = """<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <title>Kalkulator</title>
  <link rel="icon" type="image/png" href="/favicon/calc.png" />
  <style>
    * { box-sizing: border-box; user-select: none; -webkit-user-select: none; }
    html, body {
      margin: 0;
      padding: 0;
      width: 100%;
      height: 100%;
      background: #f0f0f0;
      color: #000000;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      overflow: hidden;
    }
    .calc-wrap {
      display: flex;
      flex-direction: column;
      height: 100%;
      max-width: 440px;
      margin: 0 auto;
      padding: 12px;
      gap: 10px;
    }
    .display {
      background: #f0f0f0;
      border: 1px solid gray;
      padding: 10px 12px;
      min-height: 76px;
      display: flex;
      flex-direction: column;
      justify-content: flex-end;
      align-items: flex-end;
      overflow: hidden;
    }
    .expr {
      color: #696969;
      font-size: 13px;
      min-height: 18px;
      max-width: 100%;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .res {
      color: #000000;
      font-size: 32px;
      font-weight: 700;
      line-height: 1.15;
      max-width: 100%;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .grid {
      flex: 1;
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      grid-template-rows: repeat(5, 1fr);
      gap: 6px;
    }
    button.key {
      appearance: none;
      background: #f0f0f0;
      color: #000000;
      border: 1px solid #b0b0b0;
      border-radius: 0;
      font-size: 18px;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      outline: none;
    }
    button.key:hover {
      background: #add8e6;
      border-color: #1e90ff;
    }
    button.key:active, button.key.pressed {
      background: #87ceeb;
      border-color: #1e90ff;
    }
    button.key.op {
      background: #d8d8d8;
      border-color: #b0b0b0;
    }
    button.key.op:hover {
      background: #add8e6;
      border-color: #1e90ff;
    }
    button.key.clr {
      background: lightgray;
      border-color: gray;
    }
    button.key.clr:hover {
      background: #add8e6;
      border-color: #1e90ff;
    }
    button.key.eq {
      background: #1e90ff;
      color: #f0f0f0;
      border-color: #1e90ff;
    }
    button.key.eq:hover {
      background: #87ceeb;
      color: #000000;
    }
  </style>
</head>
<body>
  <div class="calc-wrap">
    <div class="display">
      <div id="expr" class="expr"></div>
      <div id="res" class="res">0</div>
    </div>
    <div class="grid" id="grid">
      <button class="key clr" data-k="C">C</button>
      <button class="key op" data-k="CE">CE</button>
      <button class="key op" data-k="BS">&#9003;</button>
      <button class="key op" data-k="÷">&divide;</button>

      <button class="key" data-k="7">7</button>
      <button class="key" data-k="8">8</button>
      <button class="key" data-k="9">9</button>
      <button class="key op" data-k="×">&times;</button>

      <button class="key" data-k="4">4</button>
      <button class="key" data-k="5">5</button>
      <button class="key" data-k="6">6</button>
      <button class="key op" data-k="−">&minus;</button>

      <button class="key" data-k="1">1</button>
      <button class="key" data-k="2">2</button>
      <button class="key" data-k="3">3</button>
      <button class="key op" data-k="+">+</button>

      <button class="key op" data-k="±">&plusmn;</button>
      <button class="key" data-k="0">0</button>
      <button class="key" data-k=".">.</button>
      <button class="key eq" data-k="=">=</button>
    </div>
  </div>
  <script>
    const exprEl = document.getElementById("expr");
    const resEl = document.getElementById("res");
    let expr = "";
    let justEvaluated = false;

    function safeEval(input) {
      const s = input.replace(/×/g, "*").replace(/÷/g, "/").replace(/−/g, "-").replace(/\\s+/g, "");
      if (!s) return "0";
      let pos = 0;
      function parseExpr() {
        let v = parseTerm();
        while (pos < s.length && (s[pos] === "+" || s[pos] === "-")) {
          const op = s[pos++];
          const r = parseTerm();
          v = op === "+" ? v + r : v - r;
        }
        return v;
      }
      function parseTerm() {
        let v = parseUnary();
        while (pos < s.length && (s[pos] === "*" || s[pos] === "/" || s[pos] === "%")) {
          const op = s[pos++];
          const r = parseUnary();
          if ((op === "/" || op === "%") && r === 0) throw new Error("DIV0");
          v = op === "*" ? v * r : op === "/" ? v / r : v % r;
        }
        return v;
      }
      function parseUnary() {
        if (s[pos] === "+") { pos++; return parseUnary(); }
        if (s[pos] === "-") { pos++; return -parseUnary(); }
        return parsePrimary();
      }
      function parsePrimary() {
        if (s[pos] === "(") {
          pos++;
          const v = parseExpr();
          if (s[pos] !== ")") throw new Error("SYNTAX");
          pos++;
          return v;
        }
        const start = pos;
        let seenDot = false;
        while (pos < s.length && ((s[pos] >= "0" && s[pos] <= "9") || (s[pos] === "." && !seenDot))) {
          if (s[pos] === ".") seenDot = true;
          pos++;
        }
        if (pos === start) throw new Error("SYNTAX");
        return Number(s.slice(start, pos));
      }
      const val = parseExpr();
      if (pos !== s.length || !Number.isFinite(val)) throw new Error("SYNTAX");
      const clean = Math.abs(val) < 1e-12 ? 0 : val;
      if (Number.isInteger(clean) && Math.abs(clean) < 1e15) return String(clean);
      return Number(clean.toPrecision(10)).toString();
    }

    function updateView(override) {
      exprEl.textContent = expr;
      resEl.textContent = override !== undefined ? override : (expr || "0");
    }

    function flashKey(k) {
      const btn = document.querySelector(`button.key[data-k="${k}"]`);
      if (!btn) return;
      btn.classList.add("pressed");
      setTimeout(() => btn.classList.remove("pressed"), 90);
    }

    function handleInput(ch) {
      flashKey(ch);
      if (ch === "C" || ch === "CE") {
        expr = "";
        justEvaluated = false;
        updateView("0");
        return;
      }
      if (ch === "BS") {
        if (justEvaluated) { expr = ""; justEvaluated = false; }
        else { expr = expr.slice(0, -1); }
        updateView();
        return;
      }
      if (ch === "±") {
        if (expr.startsWith("-")) expr = expr.slice(1);
        else if (expr) expr = "-" + expr;
        justEvaluated = false;
        updateView();
        return;
      }
      if (ch === "=") {
        if (!expr) return;
        try {
          const out = safeEval(expr);
          exprEl.textContent = expr + " =";
          resEl.textContent = out;
          expr = out;
          justEvaluated = true;
        } catch (e) {
          exprEl.textContent = expr + " =";
          resEl.textContent = e.message === "DIV0" ? "Error (÷ 0)" : "Error";
          expr = "";
          justEvaluated = true;
        }
        return;
      }
      const isOp = ["+", "−", "×", "÷", "%"].includes(ch);
      if (justEvaluated) {
        if (!isOp) expr = "";
        justEvaluated = false;
      }
      if (isOp && expr && ["+", "−", "×", "÷", "%"].includes(expr[expr.length - 1])) {
        expr = expr.slice(0, -1) + ch;
      } else {
        expr += ch;
      }
      updateView();
    }

    document.getElementById("grid").addEventListener("click", (ev) => {
      const btn = ev.target.closest("button.key");
      if (btn) handleInput(btn.dataset.k);
    });

    window.addEventListener("keydown", (ev) => {
      const codeMap = {
        Numpad0: "0", Numpad1: "1", Numpad2: "2", Numpad3: "3", Numpad4: "4",
        Numpad5: "5", Numpad6: "6", Numpad7: "7", Numpad8: "8", Numpad9: "9",
        NumpadAdd: "+", NumpadSubtract: "−", NumpadMultiply: "×", NumpadDivide: "÷",
        NumpadDecimal: ".", NumpadEnter: "=",
      };
      const keyMap = {
        "0": "0", "1": "1", "2": "2", "3": "3", "4": "4",
        "5": "5", "6": "6", "7": "7", "8": "8", "9": "9",
        "+": "+", "-": "−", "*": "×", "/": "÷", "%": "%",
        ".": ".", ",": ".", "(": "(", ")": ")",
        Enter: "=", "=": "=",
        Backspace: "BS",
        Escape: "C", Delete: "C", c: "C", C: "C",
      };
      const mapped = codeMap[ev.code] || keyMap[ev.key];
      if (mapped) {
        ev.preventDefault();
        handleInput(mapped);
      }
    });
  </script>
</body>
</html>"""
    return body.encode("utf-8")


def render_subpage(color: str, title: str, port: int) -> bytes:
    safe_color = color if color in ICONS else "blue"
    safe_title = html.escape(title or "Jendela Lampiran SEB")
    return f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>{safe_title}</title>
  <link rel="icon" type="image/png" href="/favicon/{safe_color}.png">
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 28px; background: #f8fafc; color: #1e293b; }}
    .box {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 20px; max-width: 720px; }}
    a.btn, button {{ padding: 8px 14px; border: 1px solid #94a3b8; border-radius: 6px; background: #fff; color: #0f172a; text-decoration: none; cursor: pointer; margin-right: 8px; }}
  </style>
</head>
<body>
  <div class="box">
    <h1>{safe_title}</h1>
    <p>Halaman ini menggunakan favicon <b>{safe_color}</b>. Periksa ikon &amp; judul di pojok kiri title bar jendela ini, tombol Back/Forward, serta preview di Alt+Tab internal / Action Center.</p>
    <p>Server: <code>{html.escape(base_url_for(port))}</code></p>
    <p>
      <a class="btn" href="/">Kembali ke Portal Utama</a>
      <button onclick="history.back()">history.back()</button>
      <button onclick="window.close()">window.close()</button>
    </p>
  </div>
</body>
</html>
""".encode("utf-8")


def render_admin_dashboard(port: int) -> bytes:
    base = base_url_for(port)
    return f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>Admin Panel — Local SEB Test Server</title>
  <link rel="icon" type="image/png" href="/favicon/purple.png">
  <style>
    body {{ margin: 0; font-family: system-ui, sans-serif; background: #f1f5f9; color: #0f172a; }}
    header {{ background: #ffffff; border-bottom: 1px solid #cbd5e1; padding: 14px 24px; display: flex; justify-content: space-between; align-items: center; }}
    header h1 {{ margin: 0; font-size: 18px; }}
    main {{ max-width: 1280px; margin: 18px auto 32px; padding: 0 20px; display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 16px; }}
    .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }}
    .card.wide {{ grid-column: 1 / -1; }}
    h2 {{ margin: 0; font-size: 15px; border-bottom: 1px solid #e2e8f0; padding-bottom: 8px; }}
    label {{ font-size: 13px; display: inline-flex; align-items: center; gap: 6px; }}
    .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 8px; }}
    input[type="text"], select {{ padding: 6px 8px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 13px; width: 100%; }}
    button, a.btn {{ padding: 7px 12px; border: 1px solid #94a3b8; border-radius: 6px; background: #f8fafc; color: #0f172a; font-size: 13px; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }}
    button.primary, a.btn.primary {{ background: #1e6fd9; color: #fff; border-color: #1659b3; }}
    button.danger {{ background: #fee2e2; color: #b91c1c; border-color: #fca5a5; }}
    pre {{ margin: 0; padding: 10px; background: #0f172a; color: #e2e8f0; border-radius: 6px; font-size: 12px; overflow: auto; max-height: 260px; }}
    .row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    code {{ background: #e2e8f0; padding: 2px 5px; border-radius: 4px; font-size: 12px; }}
    img#sps-img {{ width: 100%; border-radius: 6px; border: 1px solid #cbd5e1; background: #0f172a; display: none; }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>SEB Local Test Server &mdash; Admin, Live Proctoring &amp; Custom .seb Builder</h1>
      <small>Endpoint: <code>{html.escape(base)}</code> &middot; Auto-refresh tiap 2 detik</small>
    </div>
    <div class="row">
      <a class="btn" href="/">Buka Portal Ujian (/)</a>
      <button onclick="clearLogs()">Bersihkan Log</button>
    </div>
  </header>

  <main>
    <!-- Live Video & Audio Proctoring Monitor (Real WebRTC Video + Continuous Audio) -->
    <section class="card wide">
      <h2>Live Video &amp; Audio Proctoring Monitor (Real-Time WebRTC Video + Audio)</h2>
      <small><b>Arsitektur SEB asli:</b> <i>Live Video Proctoring</i> memakai <b>WebRTC video + audio real-time</b> (tanpa per-frame JPEG / klip audio putus-putus), sedangkan <i>Screen Proctoring</i> merekam rangkaian screenshot jendela SEB + metadata untuk diputar ulang di timeline.</small>
      <div class="grid2">
        <div>
          <video id="admin-webrtc-video" autoplay playsinline controls style="width:100%;max-width:480px;border-radius:8px;border:1px solid #cbd5e1;background:#0f172a;display:none;"></video>
          <div id="cam-live-empty" style="padding:18px;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:6px;font-size:13px;color:#64748b;">Stream WebRTC kamera/audio belum aktif. Sambungkan SEB ke <code>/config/proctoring.seb</code> lalu klik <b>Live Video Proctoring (Kamera PiP) JOIN</b>.</div>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <div id="cam-live-status" style="font-size:13px;font-weight:600;color:#334155;">Status WebRTC: Menunggu peserta...</div>
          <div>
            <small>Level Suara Mikrofon Peserta (Real-Time):</small>
            <progress id="admin-mic-meter" value="0" max="100" style="width:100%;height:14px;"></progress>
          </div>
          <div class="row">
            <button class="primary" onclick="connectWebRtcViewer(true)">Hubungkan Ulang Stream WebRTC</button>
            <button onclick="toggleAdminMute()">Mute / Unmute Speaker Admin</button>
          </div>
          <pre id="cam-live-meta" style="max-height:110px;">Menunggu koneksi WebRTC dari SEB...</pre>
        </div>
      </div>
    </section>

    <!-- Live Screen Proctoring Viewer with Video-like Timeline Scrubber -->
    <section class="card wide">
      <h2>Live Screen Proctoring Viewer &amp; Timeline Playback (Window-Only Capture + Popups)</h2>
      <small>Merekam seluruh jendela SEB, popup internal, menu, modal, dan floating camera PiP. Gunakan slider timeline di bawah untuk memutar ulang seperti video.</small>
      <div class="grid2">
        <div>
          <img id="sps-img" alt="SEB Screen Proctoring Frame">
          <div id="sps-empty" style="padding:18px;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:6px;font-size:13px;color:#64748b;">Belum ada frame Screen Proctoring masuk.</div>
          <div id="sps-controls" class="row" style="margin-top:8px;display:none;">
            <button id="sps-play-btn" onclick="toggleSpsPlayback()">&#9654; Putar Timeline</button>
            <button id="sps-live-btn" class="primary" onclick="setSpsLiveMode(true)">&#9679; LIVE</button>
            <input id="sps-slider" type="range" min="0" max="0" value="0" style="flex:1;" oninput="scrubSpsFrame(this.value)">
            <span id="sps-counter" style="font-size:12px;color:#334155;">0 / 0</span>
          </div>
        </div>
        <div>
          <pre id="sps-meta">Menunggu frame Screen Proctoring...</pre>
        </div>
      </div>
    </section>

    <!-- Live SEB Server Instructions -->
    <section class="card wide">
      <h2>Kirim Instruksi Live ke SEB Server Client</h2>
      <div id="srv-conn-badge" style="font-size:12.5px;padding:6px 10px;border-radius:6px;background:#fef3c7;color:#92400e;border:1px solid #fcd34d;">Belum ada SEB Server Client terhubung — sambungkan SEB ke <code>/config/seb-server.seb</code> (atau pilih Ujian di Exam Picker) agar instruksi Lock Screen / Proctoring diterima.</div>
      <input id="inst-msg" type="text" value="Pesan pengawas lokal: Harap tetap fokus pada layar ujian." placeholder="Pesan lock screen...">
      <div class="row">
        <button class="primary" onclick="pushInstruction('lock')">Kirim Lock Screen</button>
        <button class="primary" onclick="pushInstruction('proctor_join')">Screen Proctoring JOIN</button>
        <button onclick="pushInstruction('proctor_leave')">Screen Proctoring LEAVE</button>
        <button class="primary" onclick="pushInstruction('cam_join')">Live Video Proctoring (Kamera PiP) JOIN</button>
        <button onclick="pushInstruction('cam_reconfig')">Mute Audio (Reconfigure)</button>
        <button onclick="pushInstruction('cam_unmute')">Unmute Audio (Reconfigure)</button>
        <button onclick="pushInstruction('cam_leave')">Live Video Proctoring LEAVE</button>
        <button class="danger" onclick="pushInstruction('quit')">Kirim SEB_QUIT</button>
      </div>
      <div id="inst-status" style="font-size:12px;color:#334155;">Antrean instruksi: 0</div>
    </section>

    <!-- Custom .seb Builder -->
    <section class="card wide">
      <h2>Custom <code>.seb</code> Config Builder (Live URL Generator)</h2>
      <form id="custom-form" onsubmit="return false;">
        <div class="grid2">
          <div><small>Start URL</small><input type="text" name="startURL" value="{html.escape(base)}/"></div>
          <div><small>Title Suffix</small><input type="text" name="browserWindowTitleSuffix" value="CustomTest"></div>
          <div>
            <small>UrlPolicy (Title Bar)</small>
            <select name="browserWindowShowURL">
              <option value="0">0 - Never (Judul Saja)</option>
              <option value="1">1 - LoadError</option>
              <option value="2">2 - BeforeTitle</option>
              <option value="3">3 - Always (URL Saja)</option>
            </select>
          </div>
          <div><small>Lebar Window</small><input type="text" name="mainBrowserWindowWidth" value="100%"></div>
          <div><small>Tinggi Window</small><input type="text" name="mainBrowserWindowHeight" value="100%"></div>
          <div>
            <small>Posisi Window</small>
            <select name="mainBrowserWindowPositioning">
              <option value="1">1 - Center</option>
              <option value="0">0 - Left</option>
              <option value="2">2 - Right</option>
            </select>
          </div>
          <div><small>Taskbar Height (px)</small><input type="text" name="taskBarHeight" value="40"></div>
        </div>
        <div class="row" style="margin-top:10px">
          <label><input type="checkbox" name="enableBrowserWindowToolbar" checked> Toolbar</label>
          <label><input type="checkbox" name="browserWindowAllowAddressBar"> Address Bar</label>
          <label><input type="checkbox" name="browserMediaCaptureCamera" checked> Kamera</label>
          <label><input type="checkbox" name="browserMediaCaptureMicrophone" checked> Mikrofon</label>
          <label><input type="checkbox" name="allowDownloads" checked> Downloads</label>
          <label><input type="checkbox" name="openDownloads" checked> Open Downloads</label>
          <label><input type="checkbox" name="allowUploads" checked> Uploads</label>
          <label><input type="checkbox" name="allowCustomDownUploadLocation" checked> Allow Custom Location</label>
          <label><input type="checkbox" name="browserShowFileSystemElementPath" checked> Show Full File Path</label>
          <label><input type="checkbox" name="allowDeveloperConsole" checked> DevTools</label>
          <label><input type="checkbox" name="allowFind" checked> Find</label>
          <label><input type="checkbox" name="enableZoomPage" checked> Zoom</label>
          <label><input type="checkbox" name="enableScreenProctoring"> Screen Proctoring</label>
          <label><input type="checkbox" name="showProctoringDisclaimer" checked> Proctoring Disclaimer</label>
          <label><input type="checkbox" name="sendBrowserExamKey" checked> Send CK/BEK</label>
        </div>
        <div class="row" style="margin-top:10px">
          <a id="custom-seb-link" class="btn primary" href="/config/custom.seb">Unduh / Buka custom.seb</a>
          <button type="button" onclick="copyCustomCmd()">Copy Perintah CLI</button>
          <span id="copy-msg" style="font-size:12px;color:#15803d;"></span>
        </div>
      </form>
    </section>

    <!-- Live Handshakes & Privacy-First Check -->
    <section class="card">
      <h2>SEB Server Handshakes (Cek <code>--privacy-first</code>)</h2>
      <pre id="handshakes-box">Belum ada handshake.</pre>
    </section>

    <!-- Live Pings & Logs -->
    <section class="card">
      <h2>Live SEB Server Logs &amp; Pings</h2>
      <pre id="logs-box">Belum ada log/ping.</pre>
    </section>

    <!-- Recent HTTP Requests & Proctoring -->
    <section class="card">
      <h2>Header HTTP Terakhir &amp; Proctoring Hits</h2>
      <pre id="req-box">Belum ada request.</pre>
    </section>
  </main>

  <script>
    const BASE = {json.dumps(base)};
    let lastFrameCount = -1;
    let spsHistoryLen = 0;
    let spsLiveMode = true;
    let spsPlayTimer = null;

    let viewerPc = null;
    let connectedSenderId = "";
    let viewerSessionId = "";
    let viewerAnswerApplied = false;
    let seenSenderIce = 0;

    function toggleAdminMute() {{
      const v = document.getElementById("admin-webrtc-video");
      v.muted = !v.muted;
    }}

    function closeWebRtcViewer() {{
      if (viewerPc) {{
        try {{ viewerPc.close(); }} catch (e) {{}}
        viewerPc = null;
      }}
      viewerSessionId = "";
      viewerAnswerApplied = false;
      seenSenderIce = 0;
      const v = document.getElementById("admin-webrtc-video");
      v.srcObject = null;
      v.style.display = "none";
      document.getElementById("cam-live-empty").style.display = "block";
    }}

    async function connectWebRtcViewer(force) {{
      if (viewerPc && !force) return;
      closeWebRtcViewer();
      viewerSessionId = "rtc-" + Math.random().toString(36).slice(2, 10);
      viewerPc = new RTCPeerConnection({{ iceServers: [] }});
      viewerPc.addTransceiver("video", {{ direction: "recvonly" }});
      viewerPc.addTransceiver("audio", {{ direction: "recvonly" }});
      const remoteStream = new MediaStream();
      const videoEl = document.getElementById("admin-webrtc-video");
      viewerPc.ontrack = (ev) => {{
        if (ev.streams && ev.streams[0]) {{
          videoEl.srcObject = ev.streams[0];
        }} else {{
          remoteStream.addTrack(ev.track);
          videoEl.srcObject = remoteStream;
        }}
        videoEl.style.display = "block";
        document.getElementById("cam-live-empty").style.display = "none";
        videoEl.play().catch(() => {{}});
      }};
      viewerPc.onicecandidate = (ev) => {{
        if (ev.candidate && viewerSessionId) {{
          fetch("/api/webrtc/ice", {{
            method: "POST",
            headers: {{ "Content-Type": "application/json" }},
            body: JSON.stringify({{
              role: "viewer",
              session_id: viewerSessionId,
              candidate: ev.candidate.toJSON()
            }})
          }}).catch(() => {{}});
        }}
      }};
      const offer = await viewerPc.createOffer();
      await viewerPc.setLocalDescription(offer);
      await fetch("/api/webrtc/offer", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{
          session_id: viewerSessionId,
          sdp: viewerPc.localDescription.toJSON()
        }})
      }});
    }}

    function setSpsLiveMode(live) {{
      spsLiveMode = live;
      if (live && spsPlayTimer) {{
        clearInterval(spsPlayTimer);
        spsPlayTimer = null;
        document.getElementById("sps-play-btn").textContent = "▶ Putar Timeline";
      }}
      const btn = document.getElementById("sps-live-btn");
      btn.className = live ? "primary" : "";
      if (live && spsHistoryLen > 0) {{
        scrubSpsFrame(spsHistoryLen - 1, true);
      }}
    }}

    function scrubSpsFrame(idxRaw, keepLive) {{
      const idx = Math.max(0, Math.min(spsHistoryLen - 1, parseInt(idxRaw, 10) || 0));
      if (!keepLive) setSpsLiveMode(false);
      document.getElementById("sps-slider").value = idx;
      document.getElementById("sps-counter").textContent = (idx + 1) + " / " + spsHistoryLen;
      const img = document.getElementById("sps-img");
      img.src = "/api/admin/sps-frame/" + idx + "?t=" + Date.now();
      img.style.display = "block";
      document.getElementById("sps-empty").style.display = "none";
    }}

    function toggleSpsPlayback() {{
      const btn = document.getElementById("sps-play-btn");
      if (spsPlayTimer) {{
        clearInterval(spsPlayTimer);
        spsPlayTimer = null;
        btn.textContent = "▶ Putar Timeline";
        return;
      }}
      if (spsHistoryLen <= 1) return;
      setSpsLiveMode(false);
      btn.textContent = "⏸ Jeda";
      let cur = parseInt(document.getElementById("sps-slider").value, 10) || 0;
      if (cur >= spsHistoryLen - 1) cur = 0;
      spsPlayTimer = setInterval(() => {{
        if (spsHistoryLen === 0) return;
        scrubSpsFrame(cur, false);
        cur = (cur + 1) % spsHistoryLen;
      }}, 450);
    }}

    function buildCustomUrl() {{
      const form = document.getElementById("custom-form");
      const params = new URLSearchParams();
      for (const el of form.elements) {{
        if (!el.name) continue;
        params.set(el.name, el.type === "checkbox" ? (el.checked ? "true" : "false") : el.value);
      }}
      const url = BASE + "/config/custom.seb?" + params.toString();
      document.getElementById("custom-seb-link").href = url;
      return url;
    }}

    document.getElementById("custom-form").addEventListener("input", buildCustomUrl);
    buildCustomUrl();

    async function copyCustomCmd() {{
      const url = buildCustomUrl();
      const cmd = `./seb-linux-rust/build/bin/safe-exam-browser "${{url}}" --dev-bypass --lang id`;
      try {{
        await navigator.clipboard.writeText(cmd);
        document.getElementById("copy-msg").textContent = "Perintah CLI tersalin!";
      }} catch (e) {{
        prompt("Salin perintah CLI:", cmd);
      }}
    }}

    async function pushInstruction(kind) {{
      const msg = document.getElementById("inst-msg").value;
      const r = await fetch("/api/admin/push-instruction", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{ kind, message: msg }})
      }});
      const j = await r.json();
      document.getElementById("inst-status").textContent = "Instruksi masuk antrean (" + j.queued + ")";
      pollStatus();
    }}

    async function clearLogs() {{
      await fetch("/api/admin/clear", {{ method: "POST" }});
      lastFrameCount = -1;
      spsHistoryLen = 0;
      connectedSenderId = "";
      closeWebRtcViewer();
      pollStatus();
    }}

    async function pollStatus() {{
      try {{
        const r = await fetch("/api/admin/state");
        const s = await r.json();
        document.getElementById("inst-status").textContent = "Antrean instruksi menunggu ping: " + s.instruction_queue.length;
        const badge = document.getElementById("srv-conn-badge");
        if (s.pings.length > 0) {{
          const last = s.pings[s.pings.length - 1].time;
          badge.style.background = "#dcfce7";
          badge.style.color = "#166534";
          badge.style.borderColor = "#86efac";
          badge.innerHTML = "<b>SEB Server Client TERHUBUNG</b> — Total ping: " + s.pings.length + " (terakhir " + last + "). Instruksi Lock Screen / Proctoring / Quit akan masuk dalam ~2.5 detik.";
        }} else {{
          badge.style.background = "#fef3c7";
          badge.style.color = "#92400e";
          badge.style.borderColor = "#fcd34d";
          badge.innerHTML = "Belum ada SEB Server Client terhubung — sambungkan SEB ke <code>/config/seb-server.seb</code> (lalu pilih ujian di Exam Picker) agar instruksi diterima.";
        }}
        document.getElementById("handshakes-box").textContent =
          s.handshakes.length ? JSON.stringify(s.handshakes.slice(-5), null, 2) : "Belum ada handshake.";
        document.getElementById("logs-box").textContent =
          JSON.stringify({{ total_pings: s.pings.length, last_pings: s.pings.slice(-3), logs: s.logs.slice(-10) }}, null, 2);
        document.getElementById("req-box").textContent =
          JSON.stringify({{ sps_sessions: s.sps_sessions.slice(-3), proctoring_hits: s.proctoring_hits.slice(-5), uploads: s.uploads.slice(-5), recent_requests: s.page_requests.slice(-5) }}, null, 2);

        if (s.webrtc_sender) {{
          const m = s.webrtc_sender;
          document.getElementById("cam-live-status").textContent =
            "WebRTC — Ruang: " + m.room + " | Kamera: " + m.video + " | Audio: " + m.audio +
            (m.note ? " (" + m.note + ")" : "") +
            (viewerPc ? " | ICE: " + viewerPc.iceConnectionState : "");
          document.getElementById("admin-mic-meter").value = m.mic_level || 0;
          document.getElementById("cam-live-meta").textContent = JSON.stringify(m, null, 2);

          if ((m.video !== "UNAVAILABLE" || m.audio !== "UNAVAILABLE") && m.sender_id !== connectedSenderId) {{
            connectedSenderId = m.sender_id;
            connectWebRtcViewer(true);
          }}
          if (viewerPc && viewerSessionId && s.webrtc_session_id === viewerSessionId) {{
            if (s.webrtc_answer && !viewerAnswerApplied) {{
              viewerAnswerApplied = true;
              try {{ await viewerPc.setRemoteDescription(new RTCSessionDescription(s.webrtc_answer)); }} catch (e) {{}}
            }}
            if (Array.isArray(s.webrtc_sender_ice)) {{
              while (seenSenderIce < s.webrtc_sender_ice.length) {{
                const cand = s.webrtc_sender_ice[seenSenderIce++];
                try {{ await viewerPc.addIceCandidate(new RTCIceCandidate(cand)); }} catch (e) {{}}
              }}
            }}
          }}
        }} else {{
          connectedSenderId = "";
          if (viewerPc) closeWebRtcViewer();
          document.getElementById("cam-live-status").textContent = "Status WebRTC: Menunggu peserta...";
          document.getElementById("admin-mic-meter").value = 0;
          document.getElementById("cam-live-meta").textContent = "Menunggu koneksi WebRTC dari SEB...";
        }}

        spsHistoryLen = s.sps_history_len || 0;
        if (s.sps_frames_count > 0 && spsHistoryLen > 0) {{
          document.getElementById("sps-controls").style.display = "flex";
          const slider = document.getElementById("sps-slider");
          slider.max = Math.max(0, spsHistoryLen - 1);
          if (s.sps_frames_count !== lastFrameCount) {{
            lastFrameCount = s.sps_frames_count;
            if (spsLiveMode) {{
              scrubSpsFrame(spsHistoryLen - 1, true);
            }} else {{
              document.getElementById("sps-counter").textContent = (parseInt(slider.value, 10) + 1) + " / " + spsHistoryLen;
            }}
          }}
          document.getElementById("sps-meta").textContent = JSON.stringify({{
            total_frames_received: s.sps_frames_count,
            buffered_timeline_frames: spsHistoryLen,
            latest_metadata: s.sps_latest_meta
          }}, null, 2);
        }} else {{
          document.getElementById("sps-controls").style.display = "none";
          document.getElementById("sps-img").style.display = "none";
          document.getElementById("sps-empty").style.display = "block";
          document.getElementById("sps-meta").textContent = "Menunggu frame Screen Proctoring...";
        }}
      }} catch (e) {{}}
    }}

    pollStatus();
    setInterval(pollStatus, 1000);
  </script>
</body>
</html>
""".encode("utf-8")


class LocalSebHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[{now_str()}] {self.command} {self.path} -> {fmt % args}\n")
        sys.stderr.flush()

    def send_bytes(self, status: int, content_type: str, data: bytes, extra_headers: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(length) if length > 0 else b""

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        p = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if p == "/favicon.ico":
            return self.send_bytes(200, "image/png", ICONS["green"])
        if p.startswith("/favicon/") and p.endswith(".png"):
            color = p[len("/favicon/") : -len(".png")]
            return self.send_bytes(200, "image/png", ICONS.get(color, ICONS["green"]))

        if p == "/calculator":
            return self.send_bytes(200, "text/html; charset=utf-8", render_calculator_html())

        if p == "/admin":
            return self.send_bytes(200, "text/html; charset=utf-8", render_admin_dashboard(SERVER_PORT))
        if p == "/api/admin/state":
            with STATE_LOCK:
                payload = json.dumps(STATE).encode("utf-8")
            return self.send_bytes(200, "application/json", payload)
        if p == "/api/admin/latest-screenshot":
            with STATE_LOCK:
                if not SPS_FRAMES:
                    return self.send_bytes(404, "text/plain", b"No frame yet")
                img, mime, _ = SPS_FRAMES[-1]
            return self.send_bytes(200, mime, img)
        if p.startswith("/api/admin/sps-frame/"):
            idx_str = p[len("/api/admin/sps-frame/") :]
            try:
                idx = int(idx_str)
            except ValueError:
                return self.send_bytes(400, "text/plain", b"Invalid frame index")
            with STATE_LOCK:
                if idx < 0 or idx >= len(SPS_FRAMES):
                    return self.send_bytes(404, "text/plain", b"Frame out of range")
                img, mime, _ = SPS_FRAMES[idx]
            return self.send_bytes(200, mime, img)
        if p == "/api/webrtc/poll":
            with STATE_LOCK:
                payload = {
                    "session_id": STATE["webrtc_session_id"],
                    "offer": STATE["webrtc_offer"],
                    "answer": STATE["webrtc_answer"],
                    "viewer_ice": STATE["webrtc_viewer_ice"],
                    "sender_ice": STATE["webrtc_sender_ice"],
                }
            return self.send_bytes(200, "application/json", json.dumps(payload).encode("utf-8"))

        if p == "/api/echo-headers":
            data = {
                "path": self.path,
                "configKeyHash": self.headers.get("X-SafeExamBrowser-ConfigKeyHash"),
                "requestHash": self.headers.get("X-SafeExamBrowser-RequestHash"),
                "userAgent": self.headers.get("User-Agent"),
                "acceptLanguage": self.headers.get("Accept-Language"),
                "cookie": self.headers.get("Cookie"),
            }
            return self.send_bytes(200, "application/json", json.dumps(data).encode("utf-8"))

        if p in ("/", "/exam"):
            with STATE_LOCK:
                STATE["page_requests"].append(
                    {
                        "time": now_str(),
                        "path": self.path,
                        "ck": self.headers.get("X-SafeExamBrowser-ConfigKeyHash"),
                        "bek": self.headers.get("X-SafeExamBrowser-RequestHash"),
                        "ua": self.headers.get("User-Agent"),
                    }
                )
            return self.send_bytes(
                200,
                "text/html; charset=utf-8",
                render_exam_portal(self.headers, SERVER_PORT, self.path),
            )

        if p.startswith("/proctor-cam/"):
            room = p[len("/proctor-cam/") :]
            return self.send_bytes(200, "text/html; charset=utf-8", render_proctor_cam_room(room))

        if p == "/subpage":
            color = qs.get("color", ["blue"])[0]
            title = qs.get("title", ["Jendela Lampiran SEB"])[0]
            return self.send_bytes(
                200, "text/html; charset=utf-8", render_subpage(color, title, SERVER_PORT)
            )

        if p.startswith("/config/") and p.endswith(".seb"):
            preset = p[len("/config/") : -len(".seb")]
            cfg = preset_settings(preset, SERVER_PORT, qs)
            data = build_seb_plist(cfg)
            return self.send_bytes(
                200,
                "application/seb",
                data,
                {"Content-Disposition": f'attachment; filename="{preset}.seb"'},
            )

        if p == "/download/materi-ujian.txt":
            body = (
                "Materi Ujian Lokal — Safe Exam Browser Linux\n"
                f"Waktu unduh: {datetime.datetime.now().isoformat(timespec='seconds')}\n"
                "File ini dipakai untuk menguji Downloads Popup (↓) & tombol Open.\n"
            ).encode("utf-8")
            return self.send_bytes(
                200,
                "text/plain; charset=utf-8",
                body,
                {"Content-Disposition": 'attachment; filename="materi-ujian.txt"'},
            )

        if p == "/download/slow":
            sec = max(1, min(15, int(qs.get("sec", ["4"])[0])))
            chunks = sec * 5
            chunk_size = 64 * 1024
            total = chunks * chunk_size
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(total))
            self.send_header("Content-Disposition", 'attachment; filename="paket-soal-besar.bin"')
            self.end_headers()
            block = (b"SEB-LOCAL-DOWNLOAD-TEST-BLOCK-" * 2200)[:chunk_size]
            try:
                for _ in range(chunks):
                    self.wfile.write(block)
                    self.wfile.flush()
                    time.sleep(0.2)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if p == "/files/contoh-soal.pdf":
            with STATE_LOCK:
                STATE["page_requests"].append(
                    {
                        "time": now_str(),
                        "path": p,
                        "ck": self.headers.get("X-SafeExamBrowser-ConfigKeyHash"),
                        "bek": self.headers.get("X-SafeExamBrowser-RequestHash"),
                    }
                )
            pdf = make_minimal_pdf(
                [
                    "Safe Exam Browser Linux - Uji Inline PDF Viewer",
                    "--------------------------------------------------",
                    f"Server: {base_url_for(SERVER_PORT)}",
                    f"ConfigKeyHash Header: {(self.headers.get('X-SafeExamBrowser-ConfigKeyHash') or '(none)')[:40]}",
                    f"RequestHash Header  : {(self.headers.get('X-SafeExamBrowser-RequestHash') or '(none)')[:40]}",
                    "Soal 1: Berapakah hasil dari 12 x 12?",
                    "Jawaban: 144",
                ]
            )
            return self.send_bytes(
                200,
                "application/pdf",
                pdf,
                {"Content-Disposition": 'inline; filename="contoh-soal.pdf"'},
            )

        if p == "/error/500":
            return self.send_bytes(500, "text/plain; charset=utf-8", b"500 Internal Server Error (Simulated)")
        if p == "/error/404":
            return self.send_bytes(404, "text/plain; charset=utf-8", b"404 Not Found (Simulated)")

        if p == "/sebapi/v1/discovery":
            disc = {
                "api-versions": [
                    {
                        "name": "v1",
                        "endpoints": [
                            {"name": "access-token-endpoint", "location": "/oauth/token"},
                            {"name": "seb-handshake-endpoint", "location": "/sebapi/v1/handshake"},
                            {"name": "seb-configuration-endpoint", "location": "/sebapi/v1/examconfig"},
                            {"name": "seb-ping-endpoint", "location": "/sebapi/v1/ping"},
                            {"name": "seb-log-endpoint", "location": "/sebapi/v1/log"},
                        ],
                    }
                ]
            }
            return self.send_bytes(200, "application/json", json.dumps(disc).encode("utf-8"))

        if p == "/sebapi/v1/examconfig":
            exam_id = qs.get("examId", ["exam-standard"])[0]
            mapping = {
                "exam-standard": "standard",
                "exam-proctoring": "proctoring-exam",
                "exam-sandbox": "sandbox",
                "exam-windowed": "windowed",
            }
            preset = mapping.get(exam_id, "standard")
            data = build_seb_plist(preset_settings(preset, SERVER_PORT))
            return self.send_bytes(200, "application/seb", data)

        # Real SEB Screen Proctoring Service (SPS) Health Endpoint
        if p == "/proctoring/seb-api/v1/health":
            return self.send_bytes(200, "application/json", b'{"health":0}', {"SEB_SPS_HEALTH": "0"})

        if p.startswith("/proctoring"):
            with STATE_LOCK:
                STATE["proctoring_hits"].append({"time": now_str(), "method": "GET", "path": p})
            return self.send_bytes(200, "application/json", b'{"status":"ok","health":0}')

        return self.send_bytes(404, "text/plain; charset=utf-8", b"Not Found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        p = parsed.path
        body = self.read_body()
        body_text = body.decode("utf-8", errors="replace")

        if p == "/api/webrtc/sender-ready":
            req = json.loads(body_text or "{}")
            with STATE_LOCK:
                prev = STATE["webrtc_sender"]
                if not prev or prev.get("sender_id") != req.get("sender_id"):
                    STATE["webrtc_session_id"] = ""
                    STATE["webrtc_offer"] = None
                    STATE["webrtc_answer"] = None
                    STATE["webrtc_viewer_ice"] = []
                    STATE["webrtc_sender_ice"] = []
                req["received_at"] = now_str()
                STATE["webrtc_sender"] = req
            return self.send_bytes(200, "application/json", b'{"ok":true}')

        if p == "/api/webrtc/offer":
            req = json.loads(body_text or "{}")
            with STATE_LOCK:
                STATE["webrtc_session_id"] = req.get("session_id", "")
                STATE["webrtc_offer"] = req.get("sdp")
                STATE["webrtc_answer"] = None
                STATE["webrtc_viewer_ice"] = []
                STATE["webrtc_sender_ice"] = []
            return self.send_bytes(200, "application/json", b'{"ok":true}')

        if p == "/api/webrtc/answer":
            req = json.loads(body_text or "{}")
            with STATE_LOCK:
                if req.get("session_id") == STATE["webrtc_session_id"]:
                    STATE["webrtc_answer"] = req.get("sdp")
            return self.send_bytes(200, "application/json", b'{"ok":true}')

        if p == "/api/webrtc/ice":
            req = json.loads(body_text or "{}")
            role = req.get("role", "")
            cand = req.get("candidate")
            with STATE_LOCK:
                if cand and req.get("session_id") == STATE["webrtc_session_id"]:
                    if role == "viewer":
                        STATE["webrtc_viewer_ice"].append(cand)
                    elif role == "sender":
                        STATE["webrtc_sender_ice"].append(cand)
            return self.send_bytes(200, "application/json", b'{"ok":true}')

        if p == "/api/admin/push-instruction":
            req = json.loads(body_text or "{}")
            kind = req.get("kind", "")
            msg = req.get("message", "Pesan pengawas lokal")
            inst = None
            if kind == "lock":
                inst = {
                    "instruction": "SEB_FORCE_LOCK_SCREEN",
                    "attributes": {
                        "message": msg,
                        "instruction-confirm": f"lock-{uuid.uuid4().hex[:8]}",
                    },
                }
            elif kind == "quit":
                inst = {
                    "instruction": "SEB_QUIT",
                    "attributes": {"instruction-confirm": f"quit-{uuid.uuid4().hex[:8]}"},
                }
            elif kind == "proctor_join":
                inst = {
                    "instruction": "SEB_PROCTORING",
                    "attributes": {
                        "service-type": "SCREEN_PROCTORING",
                        "method": "JOIN",
                        "screenProctoringServiceURL": f"{base_url_for(SERVER_PORT)}/proctoring",
                        "screenProctoringClientId": "local-test-client",
                        "screenProctoringClientSecret": "local-test-secret",
                        "screenProctoringGroupId": "live-group",
                        "screenProctoringClientSessionId": f"sps-live-{uuid.uuid4().hex[:6]}",
                        "instruction-confirm": f"proc-j-{uuid.uuid4().hex[:6]}",
                    },
                }
            elif kind == "proctor_leave":
                inst = {
                    "instruction": "SEB_PROCTORING",
                    "attributes": {
                        "service-type": "SCREEN_PROCTORING",
                        "method": "LEAVE",
                        "instruction-confirm": f"proc-l-{uuid.uuid4().hex[:6]}",
                    },
                }
            elif kind == "cam_join":
                inst = {
                    "instruction": "SEB_PROCTORING",
                    "attributes": {
                        "service-type": "JITSI_MEET",
                        "method": "JOIN",
                        "jitsiMeetServerURL": f"{base_url_for(SERVER_PORT)}/proctor-cam",
                        "jitsiMeetRoom": "ruang-ujian-lokal",
                        "jitsiMeetReceiveAudio": True,
                        "jitsiMeetReceiveVideo": True,
                        "jitsiMeetFeatureFlagChat": True,
                        "instruction-confirm": f"cam-j-{uuid.uuid4().hex[:6]}",
                    },
                }
            elif kind == "cam_reconfig":
                inst = {
                    "instruction": "SEB_RECONFIGURE_SETTINGS",
                    "attributes": {
                        "jitsiMeetReceiveAudio": False,
                        "jitsiMeetReceiveVideo": True,
                        "jitsiMeetFeatureFlagChat": False,
                        "instruction-confirm": f"cam-r-{uuid.uuid4().hex[:6]}",
                    },
                }
            elif kind == "cam_unmute":
                inst = {
                    "instruction": "SEB_RECONFIGURE_SETTINGS",
                    "attributes": {
                        "jitsiMeetReceiveAudio": True,
                        "jitsiMeetReceiveVideo": True,
                        "jitsiMeetFeatureFlagChat": True,
                        "instruction-confirm": f"cam-u-{uuid.uuid4().hex[:6]}",
                    },
                }
            elif kind == "cam_leave":
                with STATE_LOCK:
                    STATE["webrtc_sender"] = None
                    STATE["webrtc_session_id"] = ""
                    STATE["webrtc_offer"] = None
                    STATE["webrtc_answer"] = None
                    STATE["webrtc_viewer_ice"] = []
                    STATE["webrtc_sender_ice"] = []
                inst = {
                    "instruction": "SEB_PROCTORING",
                    "attributes": {
                        "service-type": "JITSI_MEET",
                        "method": "LEAVE",
                        "instruction-confirm": f"cam-l-{uuid.uuid4().hex[:6]}",
                    },
                }
            with STATE_LOCK:
                if inst:
                    STATE["instruction_queue"].append(inst)
                qlen = len(STATE["instruction_queue"])
            return self.send_bytes(200, "application/json", json.dumps({"queued": qlen}).encode("utf-8"))

        if p == "/api/admin/clear":
            with STATE_LOCK:
                STATE["handshakes"].clear()
                STATE["pings"].clear()
                STATE["logs"].clear()
                STATE["page_requests"].clear()
                STATE["proctoring_hits"].clear()
                STATE["sps_sessions"].clear()
                STATE["sps_frames_count"] = 0
                STATE["sps_latest_meta"] = None
                STATE["sps_history_len"] = 0
                SPS_FRAMES.clear()
                STATE["webrtc_sender"] = None
                STATE["webrtc_session_id"] = ""
                STATE["webrtc_offer"] = None
                STATE["webrtc_answer"] = None
                STATE["webrtc_viewer_ice"] = []
                STATE["webrtc_sender_ice"] = []
                STATE["uploads"].clear()
                STATE["instruction_queue"].clear()
            return self.send_bytes(200, "application/json", b'{"ok":true}')

        if p == "/upload":
            with STATE_LOCK:
                STATE["uploads"].append({"time": now_str(), "bytes": len(body)})
            return self.send_bytes(
                200,
                "application/json",
                json.dumps({"ok": True, "received_bytes": len(body)}).encode("utf-8"),
            )

        if p == "/oauth/token" or p == "/proctoring/oauth/token":
            return self.send_bytes(
                200,
                "application/json",
                b'{"access_token":"local-seb-oauth-token","token_type":"bearer","expires_in":3600}',
            )

        # Real SEB Screen Proctoring Service: Open Session
        if p == "/proctoring/seb-api/v1/session":
            sid = f"sps-local-{uuid.uuid4().hex[:8]}"
            with STATE_LOCK:
                STATE["sps_sessions"].append({"time": now_str(), "sessionId": sid, "form": body_text})
                STATE["proctoring_hits"].append({"time": now_str(), "method": "POST", "path": p, "sessionId": sid})
            return self.send_bytes(
                200,
                "application/json",
                json.dumps({"sessionId": sid}).encode("utf-8"),
                {"SEB_SPS_SESSION_ID": sid},
            )

        # Real SEB Screen Proctoring Service: Receive Screenshot Frame + Metadata
        if p.startswith("/proctoring/seb-api/v1/session/") and p.endswith("/screenshot"):
            raw_meta = self.headers.get("SEB_SPS_METADATA") or self.headers.get("metaData") or ""
            decoded_meta = urllib.parse.unquote(raw_meta)
            try:
                meta_obj = json.loads(decoded_meta) if decoded_meta else {}
            except Exception:
                meta_obj = {"raw": decoded_meta}
            fmt = (self.headers.get("SEB_SPS_IMAGE_FORMAT") or self.headers.get("imageFormat") or "png").lower()
            mime = {
                "jpg": "image/jpeg",
                "jpeg": "image/jpeg",
                "png": "image/png",
                "gif": "image/gif",
                "bmp": "image/bmp",
            }.get(fmt, "image/png")
            with STATE_LOCK:
                STATE["sps_latest_mime"] = mime
                STATE["sps_frames_count"] += 1
                frame_meta = {
                    "received_at": now_str(),
                    "bytes": len(body),
                    "format": fmt,
                    "timestamp": self.headers.get("SEB_SPS_TIMESTAMP") or self.headers.get("timestamp"),
                    "metadata": meta_obj,
                }
                STATE["sps_latest_meta"] = frame_meta
                SPS_FRAMES.append((body, mime, frame_meta))
                if len(SPS_FRAMES) > MAX_SPS_FRAMES:
                    del SPS_FRAMES[0]
                STATE["sps_history_len"] = len(SPS_FRAMES)
                STATE["proctoring_hits"].append(
                    {"time": now_str(), "method": "POST", "path": p, "bytes": len(body), "format": fmt}
                )
            return self.send_bytes(200, "application/json", b'{"status":"accepted"}')

        if p == "/sebapi/v1/handshake":
            token = f"local-conn-{uuid.uuid4().hex[:10]}"
            parsed_form = dict(urllib.parse.parse_qsl(body_text))
            with STATE_LOCK:
                STATE["handshakes"].append({"time": now_str(), "form": parsed_form, "raw": body_text})
                STATE["active_tokens"][token] = parsed_form
            exams = [
                {
                    "examId": "exam-standard",
                    "lmsType": "Local Test LMS",
                    "lmsName": "Local Test LMS",
                    "name": "Ujian 1 — Standard Exam (Toolbar + Kamera/Mic + Downloads)",
                    "url": f"{base_url_for(SERVER_PORT)}/",
                },
                {
                    "examId": "exam-proctoring",
                    "lmsType": "Local Test LMS",
                    "lmsName": "Local Test LMS",
                    "name": "Ujian 2 — Screen Proctoring Live + Disclaimer",
                    "url": f"{base_url_for(SERVER_PORT)}/",
                },
                {
                    "examId": "exam-sandbox",
                    "lmsType": "Local Test LMS",
                    "lmsName": "Local Test LMS",
                    "name": "Ujian 3 — Upload Sandbox + Additional Resource + Kalkulator App",
                    "url": f"{base_url_for(SERVER_PORT)}/",
                },
                {
                    "examId": "exam-windowed",
                    "lmsType": "Local Test LMS",
                    "lmsName": "Local Test LMS",
                    "name": "Ujian 4 — Windowed 80%x82% + Address Bar + UrlPolicy Always",
                    "url": f"{base_url_for(SERVER_PORT)}/",
                },
            ]
            return self.send_bytes(
                200,
                "application/json",
                json.dumps(exams).encode("utf-8"),
                {"SEBConnectionToken": token},
            )

        if p == "/sebapi/v1/ping":
            inst_payload = b""
            with STATE_LOCK:
                STATE["pings"].append({"time": now_str(), "body": body_text})
                if STATE["instruction_queue"]:
                    inst_payload = json.dumps(STATE["instruction_queue"].pop(0)).encode("utf-8")
            return self.send_bytes(200, "application/json", inst_payload)

        if p == "/sebapi/v1/log":
            with STATE_LOCK:
                STATE["logs"].append({"time": now_str(), "body": body_text})
            return self.send_bytes(200, "application/json", b"")

        if p.startswith("/proctoring"):
            with STATE_LOCK:
                STATE["proctoring_hits"].append(
                    {"time": now_str(), "method": "POST", "path": p, "bytes": len(body)}
                )
            return self.send_bytes(200, "application/json", b'{"status":"ok"}')

        return self.send_bytes(404, "text/plain; charset=utf-8", b"Not Found")

    def do_PATCH(self):
        _ = self.read_body()
        return self.send_bytes(
            200,
            "application/json",
            b"{}",
            {"SEBServerBEK": "local-server-bek-demo-0123456789abcdef"},
        )

    def do_PUT(self):
        _ = self.read_body()
        return self.send_bytes(200, "application/json", b"{}")

    def do_DELETE(self):
        return self.send_bytes(200, "application/json", b"{}")


def prepare_sandbox_dir():
    SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    # Remove any old calc script from sandbox upload dir so only clean exam files show up
    old_calc = SANDBOX_DIR / "seb_mini_calc.py"
    if old_calc.exists():
        old_calc.unlink(missing_ok=True)
    sample_txt = SANDBOX_DIR / "catatan_ujian.txt"
    sample_pdf = SANDBOX_DIR / "jawaban_contoh.pdf"
    sub_dir = SANDBOX_DIR / "lampiran"
    sub_dir.mkdir(exist_ok=True)
    sub_file = sub_dir / "soal_tambahan.txt"
    if not sample_txt.exists():
        sample_txt.write_text("Contoh file teks di folder sandbox lokal.\n", encoding="utf-8")
    if not sample_pdf.exists():
        sample_pdf.write_bytes(make_minimal_pdf(["Contoh File Upload Sandbox SEB"]))
    if not sub_file.exists():
        sub_file.write_text("File di dalam subfolder lampiran/ (masih di dalam sandbox).\n", encoding="utf-8")

    # Create a 100% frameless SEB-chrome Calculator with custom 26px draggable titlebar,
    # SEB light palette, and full keyboard + Numpad support (ZERO native OS GTK titlebar!)
    calc_script = TOOLS_DIR / "seb_mini_calc.py"
    calc_script.write_text(
        '''#!/usr/bin/python3
import ast
import operator
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
UNARY = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

def safe_eval(expr: str) -> str:
    clean = expr.replace("×", "*").replace("÷", "/").replace("−", "-").strip()
    if not clean:
        return "0"
    tree = ast.parse(clean, mode="eval")
    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            l = _eval(node.left)
            r = _eval(node.right)
            if isinstance(node.op, (ast.Div, ast.Mod)) and r == 0:
                raise ZeroDivisionError()
            return OPS[type(node.op)](l, r)
        if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
            return UNARY[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported expression")
    val = _eval(tree)
    if abs(val) < 1e-12:
        val = 0.0
    if val.is_integer() and abs(val) < 1e15:
        return str(int(val))
    return f"{val:.10g}"

# Strictly SEB light palette (#f0f0f0, #696969, black, lightgray, gray, #b0b0b0, #d8d8d8, #add8e6, #1e90ff, #87ceeb)
CSS = b"""
window, window.background {
  background-color: #f0f0f0;
  background-image: none;
  color: black;
}
decoration {
  box-shadow: none;
  border: none;
  margin: 0px;
}
.seb-calc-frame {
  background-color: #f0f0f0;
  border: 1px solid gray;
}
.seb-titlebar {
  background-color: #f0f0f0;
  color: black;
  min-height: 26px;
  padding-left: 8px;
}
.seb-titlebar label {
  color: black;
  font-size: 12px;
  font-weight: 600;
}
.seb-titlebar label.seb-calc-badge {
  background-color: #1e90ff;
  color: #f0f0f0;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
}
button.seb-title-btn {
  background-color: #f0f0f0;
  background-image: none;
  color: black;
  border: 1px solid #f0f0f0;
  border-radius: 0px;
  min-width: 34px;
  min-height: 26px;
  padding: 0px;
  font-size: 15px;
  box-shadow: none;
  text-shadow: none;
}
button.seb-title-btn:hover {
  background-color: #add8e6;
  border: 1px solid #1e90ff;
  color: black;
}
button.seb-title-btn:active {
  background-color: #87ceeb;
  border: 1px solid #1e90ff;
}
.seb-hairline {
  background-color: #b0b0b0;
  min-height: 1px;
}
.calc-display-box {
  background-color: #f0f0f0;
  border: 1px solid gray;
  border-radius: 0px;
  padding: 10px 12px;
}
.calc-expr { color: #696969; font-size: 12px; }
.calc-res { color: black; font-size: 28px; font-weight: 700; }
button.calc-btn {
  background-image: none;
  background-color: #f0f0f0;
  color: black;
  border: 1px solid #b0b0b0;
  border-radius: 0px;
  font-size: 16px;
  font-weight: 600;
  min-height: 44px;
  box-shadow: none;
  text-shadow: none;
}
button.calc-btn:hover { background-color: #add8e6; border-color: #1e90ff; color: black; }
button.calc-btn:active { background-color: #87ceeb; border-color: #1e90ff; color: black; }
button.calc-op { background-color: #d8d8d8; color: black; border-color: #b0b0b0; }
button.calc-op:hover { background-color: #add8e6; border-color: #1e90ff; }
button.calc-eq { background-color: #1e90ff; color: #f0f0f0; border-color: #1e90ff; }
button.calc-eq:hover { background-color: #87ceeb; border-color: #1e90ff; color: black; }
button.calc-clr { background-color: lightgray; color: black; border-color: gray; }
button.calc-clr:hover { background-color: #add8e6; border-color: #1e90ff; }
"""

class SebCalculator(Gtk.Window):
    def __init__(self):
        super().__init__(title="Kalkulator Ujian SEB")
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", False)

        # Frameless CSD (identical to SEB dialogs::make_window_frameless — zero native OS titlebar!)
        empty_tb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        empty_tb.set_no_show_all(True)
        empty_tb.hide()
        self.set_titlebar(empty_tb)
        self.set_decorated(True)
        self.set_skip_taskbar_hint(True)
        self.set_default_size(320, 430)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.CENTER)

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER
        )

        self.expr = ""
        self.just_evaluated = False

        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        frame.get_style_context().add_class("seb-calc-frame")
        self.add(frame)

        # Custom 26px draggable SEB titlebar
        title_eb = Gtk.EventBox()
        title_eb.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        title_eb.connect("button-press-event", self.on_title_drag)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title_row.get_style_context().add_class("seb-titlebar")
        title_row.set_size_request(-1, 26)
        badge = Gtk.Label(label="SEB")
        badge.get_style_context().add_class("seb-calc-badge")
        badge.set_valign(Gtk.Align.CENTER)
        title_lbl = Gtk.Label(label="Kalkulator Ujian SEB")
        title_lbl.set_xalign(0.0)
        close_btn = Gtk.Button(label="×")
        close_btn.set_can_focus(False)
        close_btn.get_style_context().add_class("seb-title-btn")
        close_btn.connect("clicked", lambda _b: self.close())
        title_row.pack_start(badge, False, False, 0)
        title_row.pack_start(title_lbl, True, True, 0)
        title_row.pack_end(close_btn, False, False, 0)
        title_eb.add(title_row)
        frame.pack_start(title_eb, False, False, 0)

        hairline = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        hairline.get_style_context().add_class("seb-hairline")
        hairline.set_size_request(-1, 1)
        frame.pack_start(hairline, False, False, 0)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)
        frame.pack_start(root, True, True, 0)

        disp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        disp.get_style_context().add_class("calc-display-box")
        self.expr_lbl = Gtk.Label(label="")
        self.expr_lbl.set_xalign(1.0)
        self.expr_lbl.set_ellipsize(3)
        self.expr_lbl.get_style_context().add_class("calc-expr")
        self.res_lbl = Gtk.Label(label="0")
        self.res_lbl.set_xalign(1.0)
        self.res_lbl.set_ellipsize(1)
        self.res_lbl.get_style_context().add_class("calc-res")
        disp.pack_start(self.expr_lbl, False, False, 0)
        disp.pack_start(self.res_lbl, False, False, 0)
        root.pack_start(disp, False, False, 0)

        grid = Gtk.Grid(row_spacing=6, column_spacing=6)
        grid.set_row_homogeneous(True)
        grid.set_column_homogeneous(True)
        rows = [
            [("C", "calc-clr"), ("CE", "calc-op"), ("⌫", "calc-op"), ("÷", "calc-op")],
            [("7", ""), ("8", ""), ("9", ""), ("×", "calc-op")],
            [("4", ""), ("5", ""), ("6", ""), ("−", "calc-op")],
            [("1", ""), ("2", ""), ("3", ""), ("+", "calc-op")],
            [("±", "calc-op"), ("0", ""), (".", ""), ("=", "calc-eq")],
        ]
        for r, row in enumerate(rows):
            for c, (label, cls) in enumerate(row):
                btn = Gtk.Button(label=label)
                btn.set_can_focus(False)
                sc = btn.get_style_context()
                sc.add_class("calc-btn")
                if cls:
                    sc.add_class(cls)
                btn.connect("clicked", lambda _b, ch=label: self.on_input(ch))
                grid.attach(btn, c, r, 1, 1)
        root.pack_start(grid, True, True, 0)

        self.connect("key-press-event", self.on_key_press)
        self.connect("destroy", Gtk.main_quit)

    def on_title_drag(self, _widget, ev):
        if ev.button == 1:
            self.begin_move_drag(1, int(ev.x_root), int(ev.y_root), ev.time)
            return True
        return False

    def update_view(self, result_override=None):
        self.expr_lbl.set_text(self.expr)
        if result_override is not None:
            self.res_lbl.set_text(result_override)
        elif not self.expr:
            self.res_lbl.set_text("0")
        else:
            self.res_lbl.set_text(self.expr)

    def on_input(self, ch: str):
        if ch in ("C", "CE"):
            self.expr = ""
            self.just_evaluated = False
            self.update_view("0")
            return
        if ch == "⌫":
            if self.just_evaluated:
                self.expr = ""
                self.just_evaluated = False
            else:
                self.expr = self.expr[:-1]
            self.update_view()
            return
        if ch == "±":
            if self.expr.startswith("-"):
                self.expr = self.expr[1:]
            elif self.expr:
                self.expr = "-" + self.expr
            self.just_evaluated = False
            self.update_view()
            return
        if ch == "=":
            if not self.expr:
                return
            try:
                res = safe_eval(self.expr)
                self.expr_lbl.set_text(self.expr + " =")
                self.res_lbl.set_text(res)
                self.expr = res
                self.just_evaluated = True
            except ZeroDivisionError:
                self.expr_lbl.set_text(self.expr + " =")
                self.res_lbl.set_text("Tidak dapat dibagi 0")
                self.expr = ""
                self.just_evaluated = True
            except Exception:
                self.res_lbl.set_text("Error")
                self.just_evaluated = True
            return

        is_op = ch in ("+", "−", "×", "÷", "%")
        if self.just_evaluated:
            if not is_op:
                self.expr = ""
            self.just_evaluated = False
        if is_op and self.expr and self.expr[-1] in ("+", "−", "×", "÷", "%"):
            self.expr = self.expr[:-1] + ch
        else:
            self.expr += ch
        self.update_view()

    def on_key_press(self, _widget, ev):
        kv = ev.keyval
        keymap = {
            Gdk.KEY_0: "0", Gdk.KEY_KP_0: "0",
            Gdk.KEY_1: "1", Gdk.KEY_KP_1: "1",
            Gdk.KEY_2: "2", Gdk.KEY_KP_2: "2",
            Gdk.KEY_3: "3", Gdk.KEY_KP_3: "3",
            Gdk.KEY_4: "4", Gdk.KEY_KP_4: "4",
            Gdk.KEY_5: "5", Gdk.KEY_KP_5: "5",
            Gdk.KEY_6: "6", Gdk.KEY_KP_6: "6",
            Gdk.KEY_7: "7", Gdk.KEY_KP_7: "7",
            Gdk.KEY_8: "8", Gdk.KEY_KP_8: "8",
            Gdk.KEY_9: "9", Gdk.KEY_KP_9: "9",
            Gdk.KEY_plus: "+", Gdk.KEY_KP_Add: "+",
            Gdk.KEY_minus: "−", Gdk.KEY_KP_Subtract: "−",
            Gdk.KEY_asterisk: "×", Gdk.KEY_KP_Multiply: "×",
            Gdk.KEY_slash: "÷", Gdk.KEY_KP_Divide: "÷",
            Gdk.KEY_period: ".", Gdk.KEY_comma: ".", Gdk.KEY_KP_Decimal: ".", Gdk.KEY_KP_Separator: ".",
            Gdk.KEY_percent: "%",
            Gdk.KEY_parenleft: "(", Gdk.KEY_parenright: ")",
            Gdk.KEY_Return: "=", Gdk.KEY_KP_Enter: "=", Gdk.KEY_equal: "=",
            Gdk.KEY_BackSpace: "⌫",
            Gdk.KEY_Escape: "C", Gdk.KEY_Delete: "C", Gdk.KEY_c: "C", Gdk.KEY_C: "C",
        }
        if kv in keymap:
            self.on_input(keymap[kv])
            return True
        return False

if __name__ == "__main__":
    win = SebCalculator()
    win.show_all()
    Gtk.main()
''',
        encoding="utf-8",
    )
    calc_script.chmod(calc_script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def main():
    global SERVER_PORT
    parser = argparse.ArgumentParser(description="Interactive Local Python SEB Test Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    args = parser.parse_args()
    SERVER_PORT = args.port
    prepare_sandbox_dir()

    http.server.ThreadingHTTPServer.allow_reuse_address = True
    srv = http.server.ThreadingHTTPServer((args.host, args.port), LocalSebHandler)
    base = f"http://{args.host}:{args.port}"
    print("=" * 68)
    print(f"  Local SEB Test Server aktif di : {base}")
    print(f"  Portal Ujian (buka di SEB)     : {base}/")
    print(f"  Admin + Live Proctoring Viewer : {base}/admin")
    print(f"  Sandbox Upload Directory       : {SANDBOX_DIR}")
    print("=" * 68)
    sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")


if __name__ == "__main__":
    main()
