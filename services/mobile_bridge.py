"""Mobile Companion PWA Server (port 8770), Remote Tunnel, & Android Phone Control Bridge."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import psutil

MOBILE_PORT = 8770
IS_WINDOWS = sys.platform == "win32"

ANDROID_APP_PACKAGES = {
    "whatsapp": "com.whatsapp",
    "youtube": "com.google.android.youtube",
    "spotify": "com.spotify.music",
    "instagram": "com.instagram.android",
    "chrome": "com.android.chrome",
    "maps": "com.google.android.apps.maps",
    "phone": "com.android.dialer",
    "camera": "com.android.camera",
}


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return str(ip)
    except Exception:
        return "127.0.0.1"


def find_adb_executable() -> str | None:
    exe = shutil.which("adb")
    if exe:
        return exe
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe",
        Path("C:/platform-tools/adb.exe"),
        Path.home() / "platform-tools" / "adb.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def find_cloudflared_executable() -> str | None:
    exe = shutil.which("cloudflared")
    if exe:
        return exe
    for c in (
        Path("C:/Program Files/cloudflared/cloudflared.exe"),
        Path("C:/Program Files (x86)/cloudflared/cloudflared.exe"),
        Path.home() / "cloudflared.exe",
    ):
        if c.exists():
            return str(c)
    return None


def synthesize_mobile_voice_b64(text: str, gender: str = "male") -> str:
    """Synthesize natural neural voice MP3 as base64 for mobile playback."""
    clean = re.sub(r"[*_`#•✦✔✘]+", " ", text).strip()
    if not clean:
        return ""
    voice = "en-IN-NeerjaNeural" if gender == "female" else "en-IN-PrabhatNeural"
    tmp_path = Path(tempfile.gettempdir()) / f"leo_mob_{int(time.time() * 1000)}.mp3"
    try:
        import edge_tts

        async def _save() -> None:
            comm = edge_tts.Communicate(clean, voice, rate="+6%")
            await comm.save(str(tmp_path))

        asyncio.run(_save())
        if tmp_path.exists() and tmp_path.stat().st_size > 0:
            return base64.b64encode(tmp_path.read_bytes()).decode("ascii")
    except Exception:
        pass
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
    return ""


MOBILE_PWA_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <meta name="theme-color" content="#070b18" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <link rel="manifest" href="/manifest.json" />
  <title>LEO</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Inter', 'Segoe UI', sans-serif; -webkit-tap-highlight-color: transparent; }
    body {
      min-height: 100vh;
      background: #050814;
      color: #f8fafc;
      padding: 20px 16px 34px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      overflow-x: hidden;
      position: relative;
    }
    /* Ambient 3D Liquid Spheres */
    .bg-sphere {
      position: fixed;
      border-radius: 50%;
      filter: blur(55px);
      pointer-events: none;
      z-index: 0;
      animation: drift 9s ease-in-out infinite alternate;
    }
    .s1 { width: 240px; height: 240px; top: -60px; left: -60px; background: rgba(56, 189, 248, 0.42); }
    .s2 { width: 260px; height: 260px; bottom: -70px; right: -70px; background: rgba(168, 85, 247, 0.45); animation-direction: alternate-reverse; }
    .s3 { width: 180px; height: 180px; top: 42%; left: 30%; background: rgba(236, 72, 153, 0.28); }
    @keyframes drift {
      0% { transform: translate(0, 0) scale(1); }
      100% { transform: translate(18px, -14px) scale(1.1); }
    }

    /* Apple 3D Liquid Glass Surface */
    .liquid-card {
      position: relative;
      z-index: 2;
      background: linear-gradient(150deg, rgba(255,255,255,0.20) 0%, rgba(130,170,235,0.12) 48%, rgba(20,34,70,0.36) 100%);
      backdrop-filter: blur(36px) saturate(190%);
      -webkit-backdrop-filter: blur(36px) saturate(190%);
      border-radius: 28px;
      padding: 18px;
      border: 1px solid rgba(255,255,255,0.48);
      box-shadow:
        0 18px 40px rgba(0,0,0,0.55),
        inset 0 2px 3px rgba(255,255,255,0.52),
        inset 0 -2px 4px rgba(255,255,255,0.18);
      overflow: hidden;
    }
    .row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
    .pill {
      font-size: 11px;
      font-weight: 600;
      padding: 5px 11px;
      border-radius: 99px;
      background: rgba(255,255,255,0.16);
      border: 1px solid rgba(255,255,255,0.28);
      color: #f1f5f9;
    }
    /* Central Glowing LEO Orb */
    .orb-wrap {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;
      padding: 10px 0 6px;
    }
    .leo-orb {
      width: 88px;
      height: 88px;
      border-radius: 50%;
      background: radial-gradient(circle at 32% 28%, #ffffff 0%, #38bdf8 48%, #6366f1 100%);
      box-shadow: 0 0 38px rgba(56, 189, 248, 0.55), inset 0 2px 6px rgba(255,255,255,0.85);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 28px;
      cursor: pointer;
      transition: transform 0.25s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.3s ease;
    }
    .leo-orb:active { transform: scale(0.92); }
    .leo-orb.listening {
      background: radial-gradient(circle at 32% 28%, #ffffff 0%, #34d399 48%, #059669 100%);
      box-shadow: 0 0 46px rgba(52, 211, 153, 0.78), inset 0 2px 6px rgba(255,255,255,0.85);
      animation: pulseOrb 1.3s ease-in-out infinite;
    }
    .leo-orb.thinking {
      background: radial-gradient(circle at 32% 28%, #ffffff 0%, #fbbf24 48%, #ea580c 100%);
      box-shadow: 0 0 44px rgba(251, 191, 36, 0.72);
    }
    @keyframes pulseOrb {
      0%, 100% { transform: scale(1); }
      50% { transform: scale(1.08); }
    }
    .leo-reply {
      font-size: 14px;
      line-height: 1.45;
      text-align: center;
      color: #f8fafc;
      min-height: 38px;
      padding: 0 6px;
    }
    .input-pill {
      display: flex;
      align-items: center;
      gap: 8px;
      background: rgba(10, 18, 38, 0.45);
      border: 1px solid rgba(255,255,255,0.34);
      border-radius: 99px;
      padding: 5px 6px 5px 16px;
      margin-top: 8px;
    }
    .input-pill input {
      flex: 1;
      background: transparent;
      border: none;
      outline: none;
      color: #fff;
      font-size: 14px;
    }
    .input-pill input::placeholder { color: rgba(226, 232, 240, 0.62); }
    .send-dot {
      width: 36px;
      height: 36px;
      border-radius: 50%;
      border: none;
      background: linear-gradient(135deg, #38bdf8, #818cf8);
      color: #fff;
      font-weight: 700;
      cursor: pointer;
    }
    .glass-action {
      background: rgba(255,255,255,0.14);
      border: 1px solid rgba(255,255,255,0.30);
      color: #fff;
      padding: 10px 14px;
      border-radius: 18px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      transition: transform 0.15s ease, background 0.15s ease;
    }
    .glass-action:active { transform: scale(0.95); background: rgba(255,255,255,0.28); }
    .action-row { display: flex; gap: 8px; flex-wrap: wrap; }
    .action-row > * { flex: 1; min-width: 90px; text-align: center; }
    input[type="range"] { width: 100%; accent-color: #7dd3fc; }
  </style>
</head>
<body>
  <div class="bg-sphere s1"></div>
  <div class="bg-sphere s2"></div>
  <div class="bg-sphere s3"></div>

  <!-- Top Status Bar -->
  <div class="row" style="position:relative; z-index:2; padding: 0 4px;">
    <span class="pill" id="sysStats">PC • --%</span>
    <div style="display:flex; gap:6px; align-items:center;">
      <input id="pinInput" type="password" placeholder="PIN" style="width:62px; padding:4px 8px; border-radius:99px; border:1px solid rgba(255,255,255,0.3); background:rgba(10,18,38,0.45); color:#fff; font-size:11px; text-align:center;" />
      <span class="pill" id="leoState">Ready</span>
    </div>
  </div>

  <!-- Hero 3D LEO Liquid Orb Card -->
  <div class="liquid-card">
    <div class="orb-wrap">
      <div id="leoOrb" class="leo-orb" onclick="toggleHelmetMode()">🎙️</div>
      <div style="font-size:11px; color:#cbd5e1;" id="orbHint">Tap orb for Helmet Hands-Free Mode</div>
      <div class="leo-reply" id="leoText">Sollu machi! Ready to help.</div>
    </div>
    <form class="input-pill" onsubmit="event.preventDefault(); sendCmd();">
      <input id="cmdInput" placeholder="Tell Leo (e.g. call Appa, open Chrome)..." />
      <button type="submit" class="send-dot">↑</button>
    </form>
  </div>

  <!-- Contacts & Quick Call Pill -->
  <div class="liquid-card" style="padding:14px 16px;">
    <div class="row" style="margin-bottom:10px;">
      <span style="font-size:13px; font-weight:600;">Contacts & Calls</span>
      <span class="pill" id="contactsBadge">0 saved</span>
    </div>
    <div class="action-row" style="margin-bottom:8px;">
      <button class="glass-action" onclick="syncContacts()">📇 Sync Contacts</button>
      <button class="glass-action" onclick="document.getElementById('vcfInput').click()">📂 Import .vcf</button>
      <button class="glass-action" onclick="toggleAddContact()">➕ Add</button>
    </div>
    <input id="vcfInput" type="file" accept=".vcf,text/vcard" style="display:none;" onchange="importVcf(this.files[0])" />
    <div id="addContactBox" style="display:none; gap:6px; margin-bottom:8px; flex-wrap:wrap;">
      <input id="cName" class="pin-box" style="flex:1; min-width:100px; text-align:left; padding:8px 10px;" placeholder="Name (e.g. Appa)" />
      <input id="cTel" class="pin-box" style="flex:1; min-width:120px; text-align:left; padding:8px 10px;" placeholder="+91..." />
      <button class="glass-action" style="flex:0 0 auto; padding:8px 14px;" onclick="saveQuickContact()">Save</button>
    </div>
    <div class="action-row">
      <button class="glass-action" onclick="phone('end_call')">📵 Cut Call</button>
      <button class="glass-action" onclick="phone('answer_call')">📲 Answer</button>
    </div>
  </div>

  <!-- Media & Volume Liquid Pill -->
  <div class="liquid-card" style="padding:14px 16px;">
    <div class="row" style="margin-bottom:10px;">
      <span style="font-size:13px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:220px;" id="mediaTitle">PC Media</span>
      <span class="pill" id="volVal">50%</span>
    </div>
    <div class="action-row" style="margin-bottom:10px;">
      <button class="glass-action" onclick="post('/api/media', {action:'previous'})">⏮</button>
      <button class="glass-action" onclick="post('/api/media', {action:'play_pause'})">⏯</button>
      <button class="glass-action" onclick="post('/api/media', {action:'next'})">⏭</button>
    </div>
    <input id="volSlider" type="range" min="0" max="100" value="50" oninput="onVolSlide(this.value)" />
  </div>

  <!-- Quick PC Actions -->
  <div class="action-row" style="position:relative; z-index:2;">
    <button class="glass-action" onclick="post('/api/pc/action', {action:'screenshot'})">📸 Screenshot</button>
    <button class="glass-action" onclick="post('/api/pc/action', {action:'routine_work'})">💼 Work Mode</button>
    <button class="glass-action" onclick="post('/api/pc/action', {action:'lock'})">🔒 Lock PC</button>
  </div>

  <script>
    const pinEl = document.getElementById('pinInput');
    pinEl.value = localStorage.getItem('leo_pin') || '2026';
    pinEl.addEventListener('change', () => localStorage.setItem('leo_pin', pinEl.value));
    let currentAudio = null;

    async function post(url, body) {
      const r = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Leo-Pin': pinEl.value || '2026' },
        body: JSON.stringify(body)
      });
      return r.json();
    }

    function playNaturalVoice(audioB64, fallbackText) {
      if (currentAudio) { currentAudio.pause(); currentAudio = null; }
      if (audioB64) {
        currentAudio = new Audio('data:audio/mpeg;base64,' + audioB64);
        currentAudio.play().catch(() => {});
        return;
      }
      if (fallbackText && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(fallbackText);
        u.lang = 'en-IN';
        window.speechSynthesis.speak(u);
      }
    }

    async function askLeo(text) {
      const orb = document.getElementById('leoOrb');
      orb.className = 'leo-orb thinking';
      document.getElementById('leoState').textContent = 'Thinking...';
      document.getElementById('leoText').textContent = text;
      const res = await post('/api/leo/ask', { text });
      orb.className = helmetOn ? 'leo-orb listening' : 'leo-orb';
      document.getElementById('leoState').textContent = helmetOn ? 'Listening' : 'Ready';
      if (res.reply) {
        document.getElementById('leoText').textContent = res.reply;
        playNaturalVoice(res.audio_b64 || '', res.reply);
      }
      if (res.phone_action) {
        const pa = res.phone_action;
        if (window.LeoAndroid) {
          if (pa.action === 'call' && pa.number) window.LeoAndroid.callNumber(pa.number);
          else if (pa.action === 'end_call') window.LeoAndroid.endCall();
          else if (pa.action === 'answer_call') window.LeoAndroid.answerCall();
          else if (pa.action === 'media_next') window.LeoAndroid.mediaControl('next');
          else if (pa.action === 'media_prev') window.LeoAndroid.mediaControl('prev');
          else if (pa.action === 'media_play_pause') window.LeoAndroid.mediaControl('play_pause');
        } else if (pa.action === 'call' && pa.number) {
          setTimeout(() => { window.location.href = 'tel:' + pa.number; }, 650);
        }
      }
    }

    function sendCmd() {
      const el = document.getElementById('cmdInput');
      if (!el.value.trim()) return;
      const t = el.value.trim();
      el.value = '';
      askLeo(t);
    }

    function onVolSlide(val) {
      document.getElementById('volVal').textContent = val + '%';
      post('/api/volume', { level: Number(val) });
    }

    function toggleAddContact() {
      const box = document.getElementById('addContactBox');
      box.style.display = box.style.display === 'none' ? 'flex' : 'none';
    }

    async function saveQuickContact() {
      const name = document.getElementById('cName').value.trim();
      const tel = document.getElementById('cTel').value.trim();
      if (!name || !tel) {
        document.getElementById('leoText').textContent = 'Enter both name and number!';
        return;
      }
      const r = await post('/api/contacts/sync', { contacts: [{ name, tel }] });
      if (r.error) {
        document.getElementById('leoText').textContent = 'Sync error: ' + r.error;
        return;
      }
      document.getElementById('contactsBadge').textContent = (r.count || 0) + ' saved';
      document.getElementById('leoText').textContent = `Saved ${name} machi!`;
      document.getElementById('cName').value = '';
      document.getElementById('cTel').value = '';
      document.getElementById('addContactBox').style.display = 'none';
    }

    async function importVcf(file) {
      if (!file) return;
      try {
        const text = await file.text();
        const cards = text.split(/BEGIN:VCARD/i);
        const list = [];
        for (const card of cards) {
          const fnMatch = card.match(/^FN[^:]*:(.+)$/im);
          const telMatch = card.match(/^TEL[^:]*:(.+)$/im);
          if (fnMatch && telMatch) {
            const name = fnMatch[1].trim();
            const tel = telMatch[1].trim();
            if (name && tel) list.push({ name, tel });
          }
        }
        if (!list.length) {
          document.getElementById('leoText').textContent = 'No contacts found in .vcf file';
          return;
        }
        const r = await post('/api/contacts/sync', { contacts: list });
        if (r.error) {
          document.getElementById('leoText').textContent = 'Sync error: ' + r.error;
          return;
        }
        document.getElementById('contactsBadge').textContent = (r.count || 0) + ' saved';
        document.getElementById('leoText').textContent = `Imported ${list.length} contacts machi!`;
      } catch (e) {
        document.getElementById('leoText').textContent = 'VCF import failed: ' + (e.message || e);
      }
    }

    async function syncContacts() {
      try {
        if (window.LeoAndroid && window.LeoAndroid.getContacts) {
          const list = JSON.parse(window.LeoAndroid.getContacts());
          const r = await post('/api/contacts/sync', { contacts: list });
          if (r.error) {
            document.getElementById('leoText').textContent = 'Sync error: ' + r.error;
            return;
          }
          document.getElementById('contactsBadge').textContent = (r.count || 0) + ' saved';
          document.getElementById('leoText').textContent = `Synced ${list.length} contacts machi!`;
          return;
        }
        if ('contacts' in navigator && 'ContactsManager' in window) {
          const picked = await navigator.contacts.select(['name', 'tel'], { multiple: true });
          const clean = picked.map(c => ({
            name: Array.isArray(c.name) ? (c.name[0] || '') : (c.name || ''),
            tel: Array.isArray(c.tel) ? (c.tel[0] || '') : (c.tel || '')
          })).filter(c => c.name && c.tel);
          if (!clean.length) {
            document.getElementById('leoText').textContent = 'No contact selected — try Import .vcf or + Add';
            document.getElementById('addContactBox').style.display = 'flex';
            return;
          }
          const r = await post('/api/contacts/sync', { contacts: clean });
          if (r.error) {
            document.getElementById('leoText').textContent = 'Sync error: ' + r.error;
            return;
          }
          document.getElementById('contactsBadge').textContent = (r.count || 0) + ' saved';
          document.getElementById('leoText').textContent = `Synced ${clean.length} contacts machi!`;
          return;
        }
        document.getElementById('addContactBox').style.display = 'flex';
        document.getElementById('leoText').textContent = 'Browser picker unavailable — use Import .vcf or + Add below!';
      } catch (e) {
        document.getElementById('addContactBox').style.display = 'flex';
        document.getElementById('leoText').textContent = 'Picker skipped — use Import .vcf or + Add!';
      }
    }

    function phone(action, target='') {
      if (window.LeoAndroid) {
        if (action === 'end_call') return window.LeoAndroid.endCall();
        if (action === 'answer_call') return window.LeoAndroid.answerCall();
        if (action === 'media_next') return window.LeoAndroid.mediaControl('next');
      }
      post('/api/phone', { action, target });
    }

    let helmetOn = false;
    let recog = null;
    function toggleHelmetMode() {
      const orb = document.getElementById('leoOrb');
      const hint = document.getElementById('orbHint');
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) {
        document.getElementById('leoText').textContent = 'Use Chrome on Android for Helmet Voice Mode';
        return;
      }
      helmetOn = !helmetOn;
      if (helmetOn) {
        orb.className = 'leo-orb listening';
        hint.textContent = '🏍️ Helmet Mode ON — Say "Hey Leo..."';
        document.getElementById('leoState').textContent = 'Listening';
        startRecognition(SR);
      } else {
        orb.className = 'leo-orb';
        hint.textContent = 'Tap orb for Helmet Hands-Free Mode';
        document.getElementById('leoState').textContent = 'Ready';
        if (recog) recog.stop();
      }
    }

    function startRecognition(SR) {
      if (!helmetOn) return;
      recog = new SR();
      recog.lang = 'en-IN';
      recog.continuous = true;
      recog.interimResults = false;
      recog.onresult = (e) => {
        const last = e.results[e.results.length - 1];
        if (!last || !last.isFinal) return;
        const txt = last[0].transcript.trim();
        const low = txt.toLowerCase();
        const idx = low.indexOf('leo');
        if (idx !== -1) {
          const cmd = txt.slice(idx + 3).replace(/^[ ,.:!?]+/, '');
          if (cmd) askLeo(cmd);
          else askLeo('Leo');
        }
      };
      recog.onend = () => { if (helmetOn) setTimeout(() => startRecognition(SR), 300); };
      try { recog.start(); } catch {}
    }

    async function refresh() {
      try {
        const res = await fetch('/api/status', { headers: { 'X-Leo-Pin': pinEl.value || '2026' } });
        const d = await res.json();
        document.getElementById('sysStats').textContent = `CPU ${d.cpu}% • RAM ${d.ram}% • ${d.battery}%`;
        if (d.media_title) document.getElementById('mediaTitle').textContent = d.media_title;
        if (typeof d.volume === 'number') {
          document.getElementById('volSlider').value = d.volume;
          document.getElementById('volVal').textContent = d.volume + '%';
        }
        if (typeof d.contacts_count === 'number') {
          document.getElementById('contactsBadge').textContent = d.contacts_count + ' saved';
        }
      } catch {}
    }
    refresh();
    setInterval(refresh, 3500);
  </script>
</body>
</html>
"""


class MobileBridgeService:
    """Hosts the Mobile Companion PWA, optional Cloudflare Tunnel, & Android Phone Control."""

    def __init__(
        self,
        port: int = MOBILE_PORT,
        pin: str = "2026",
        enable_tunnel: bool = True,
        event_bus: Any | None = None,
        settings: Any | None = None,
        leo_agent: Any | None = None,
        toolbox: Any | None = None,
        media_service: Any | None = None,
        system_monitor: Any | None = None,
    ) -> None:
        self._port = port
        self._pin = pin
        self._enable_tunnel = enable_tunnel
        self._bus = event_bus
        self._settings = settings
        self._leo_agent = leo_agent
        self._toolbox = toolbox
        self._media_service = media_service
        self._system_monitor = system_monitor
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._tunnel_proc: subprocess.Popen[str] | None = None
        self._public_url: str = ""
        self._live_volume = 50
        self._live_media = ""

        if self._bus is not None:
            self._bus.volume_updated.connect(self._on_vol)
            self._bus.media_updated.connect(self._on_media)

    def _on_vol(self, data: Any) -> None:
        self._live_volume = int(getattr(data, "level", 50))

    def _on_media(self, data: Any) -> None:
        title = getattr(data, "title", "") or ""
        self._live_media = title[:32] if getattr(data, "available", False) and title else ""

    def attach(
        self,
        leo_agent: Any | None = None,
        toolbox: Any | None = None,
        media_service: Any | None = None,
        system_monitor: Any | None = None,
    ) -> None:
        if leo_agent is not None:
            self._leo_agent = leo_agent
        if toolbox is not None:
            self._toolbox = toolbox
        if media_service is not None:
            self._media_service = media_service
        if system_monitor is not None:
            self._system_monitor = system_monitor

    @property
    def mobile_url(self) -> str:
        return self._public_url or f"http://{get_lan_ip()}:{self._port}"

    @property
    def lan_url(self) -> str:
        return f"http://{get_lan_ip()}:{self._port}"

    def start(self) -> None:
        if self._server is not None:
            return
        svc = self

        class _Handler(BaseHTTPRequestHandler):
            def _is_authorized(self) -> bool:
                client_ip = self.client_address[0]
                if client_ip.startswith(("127.", "192.168.", "10.")):
                    return True
                sent_pin = self.headers.get("X-Leo-Pin", "")
                return not svc._pin or sent_pin == svc._pin

            def _json(self, code: int, data: dict[str, Any]) -> None:
                body = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = self.path.split("?")[0]
                if path in ("/", "/index.html"):
                    body = MOBILE_PWA_HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/manifest.json":
                    self._json(
                        200,
                        {
                            "name": "LEO",
                            "short_name": "LEO",
                            "start_url": "/",
                            "display": "standalone",
                            "background_color": "#050814",
                            "theme_color": "#070b18",
                        },
                    )
                elif path == "/api/status":
                    if not self._is_authorized():
                        self._json(401, {"error": "Invalid PIN"})
                        return
                    self._json(200, svc.get_status_snapshot())
                else:
                    self._json(404, {"error": "Not found"})

            def do_POST(self) -> None:
                if not self._is_authorized():
                    self._json(401, {"error": "Invalid PIN"})
                    return
                n = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(n).decode("utf-8", errors="ignore") if n > 0 else "{}"
                try:
                    payload = json.loads(raw)
                except Exception:
                    payload = {}

                path = self.path.rstrip("/")
                if path == "/api/leo/ask":
                    txt = str(payload.get("text", "")).strip()
                    if svc._leo_agent is not None and hasattr(svc._leo_agent, "ask_sync"):
                        res = svc._leo_agent.ask_sync(txt)
                        gender = getattr(svc._settings, "leo_voice_gender", "male") if svc._settings else "male"
                        res["audio_b64"] = synthesize_mobile_voice_b64(res.get("reply", ""), gender=gender)
                        self._json(200, res)
                    else:
                        self._json(200, {"ok": False, "reply": "LEO agent not ready", "phone_action": None})
                elif path == "/api/contacts/sync":
                    contacts = payload.get("contacts", [])
                    count = 0
                    if svc._leo_agent is not None and hasattr(svc._leo_agent, "_memory"):
                        for c in contacts:
                            name = str(c.get("name", "")).strip()
                            tel = str(c.get("tel", "")).strip()
                            if name and tel:
                                svc._leo_agent._memory.remember_fact(f"contact_{name.lower()}", f"{name}: {tel}")
                                count += 1
                        all_facts = svc._leo_agent._memory.snapshot().get("facts", {})
                        total = sum(1 for k in all_facts if k.startswith("contact_"))
                    else:
                        total = count
                    self._json(200, {"ok": True, "synced": count, "count": total})
                elif path == "/api/leo/command":
                    txt = str(payload.get("text", "")).strip()
                    if txt and svc._leo_agent is not None:
                        svc._leo_agent.handle_user_command(txt)
                    self._json(200, {"ok": True})
                elif path == "/api/leo/voice":
                    if svc._leo_agent is not None:
                        svc._leo_agent.trigger_voice_interaction()
                    self._json(200, {"ok": True})
                elif path == "/api/media":
                    act = str(payload.get("action", "play_pause"))
                    if svc._toolbox is not None:
                        svc._toolbox.execute("media_control", {"action": act})
                    self._json(200, {"ok": True})
                elif path == "/api/volume":
                    if svc._toolbox is not None:
                        svc._toolbox.execute("set_volume", payload)
                    self._json(200, {"ok": True})
                elif path == "/api/pc/action":
                    act = str(payload.get("action", ""))
                    if svc._toolbox is not None:
                        if act == "lock":
                            svc._toolbox.execute("power_action", {"action": "lock"})
                        elif act == "screenshot":
                            svc._toolbox.execute("take_screenshot", {})
                        elif act == "routine_work":
                            svc._toolbox.execute("run_routine", {"routine": "work"})
                    self._json(200, {"ok": True})
                elif path == "/api/phone":
                    res = svc.phone_action(
                        action=str(payload.get("action", "")),
                        target=str(payload.get("target", "")),
                    )
                    self._json(200, res)
                else:
                    self._json(404, {"error": "Unknown endpoint"})

            def log_message(self, format: str, *args: Any) -> None:
                pass

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0", self._port), _Handler)
            self._thread = threading.Thread(
                target=self._server.serve_forever,
                name="LEO-MobileHub",
                daemon=True,
            )
            self._thread.start()
            if self._enable_tunnel:
                self._start_tunnel()
        except OSError:
            self._server = None

    def _start_tunnel(self) -> None:
        cf = find_cloudflared_executable()
        if not cf:
            return
        try:
            self._tunnel_proc = subprocess.Popen(
                [cf, "tunnel", "--url", f"http://127.0.0.1:{self._port}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )

            def _read_url() -> None:
                if not self._tunnel_proc or not self._tunnel_proc.stdout:
                    return
                for line in self._tunnel_proc.stdout:
                    m = re.search(r"https://[a-zA-Z0-9.-]+\.trycloudflare\.com", line)
                    if m:
                        self._public_url = m.group(0)
                        break

            threading.Thread(target=_read_url, name="LEO-CloudflareTunnel", daemon=True).start()
        except Exception:
            pass

    def stop(self) -> None:
        if self._tunnel_proc is not None:
            try:
                self._tunnel_proc.terminate()
            except Exception:
                pass
            self._tunnel_proc = None
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None

    def _run_adb(self, args: list[str]) -> tuple[bool, str]:
        adb = find_adb_executable()
        if not adb:
            return False, "ADB not installed"
        try:
            r = subprocess.run([adb] + args, capture_output=True, text=True, timeout=6)
            out = (r.stdout or r.stderr).strip()
            return r.returncode == 0, out
        except Exception as exc:
            return False, str(exc)

    def is_adb_connected(self) -> bool:
        ok, out = self._run_adb(["devices"])
        if not ok:
            return False
        lines = [ln for ln in out.splitlines()[1:] if ln.strip() and "device" in ln]
        return len(lines) > 0

    def get_status_snapshot(self) -> dict[str, Any]:
        batt = psutil.sensors_battery()
        contacts_count = 0
        if self._leo_agent is not None and hasattr(self._leo_agent, "_memory"):
            facts = self._leo_agent._memory.snapshot().get("facts", {})
            contacts_count = sum(1 for k in facts if k.startswith("contact_"))
        return {
            "cpu": round(psutil.cpu_percent(interval=None), 1),
            "ram": round(psutil.virtual_memory().percent, 1),
            "battery": int(round(batt.percent)) if batt else 100,
            "adb_connected": self.is_adb_connected(),
            "mobile_url": self.mobile_url,
            "lan_url": self.lan_url,
            "public_url": self._public_url,
            "leo_state": "Ready",
            "leo_text": f"Open {self.mobile_url} on your phone",
            "media_title": self._live_media or "PC Media",
            "volume": self._live_volume,
            "contacts_count": contacts_count,
        }

    def phone_action(self, action: str, target: str = "") -> dict[str, Any]:
        act = action.lower().strip()
        tgt = target.strip()

        if act == "connect_wifi":
            if not tgt:
                return {"ok": False, "error": "Provide phone IP (e.g. 192.168.1.12:5555)"}
            addr = tgt if ":" in tgt else f"{tgt}:5555"
            ok, out = self._run_adb(["connect", addr])
            return {"ok": ok, "output": out}

        adb = find_adb_executable()
        has_dev = self.is_adb_connected() if adb else False

        if act == "call":
            if not tgt:
                return {"ok": False, "error": "Phone number is required"}
            clean_num = "".join(c for c in tgt if c.isdigit() or c == "+")
            if has_dev:
                ok, out = self._run_adb(["shell", "am", "start", "-a", "android.intent.action.CALL", "-d", f"tel:{clean_num}"])
                return {"ok": ok, "method": "adb", "number": clean_num, "output": out}
            if IS_WINDOWS:
                try:
                    os.startfile(f"tel:{clean_num}")  # type: ignore[attr-defined]
                except Exception:
                    pass
                return {"ok": True, "method": "phone_dial", "number": clean_num}
            return {"ok": False, "error": "Connect Android via ADB or Windows Phone Link"}

        if not has_dev:
            return {
                "ok": False,
                "error": "No Android device connected over ADB. Connect USB Debugging or Tailscale/Wi-Fi ADB.",
            }

        keyevents = {
            "end_call": "KEYCODE_ENDCALL",
            "answer_call": "KEYCODE_CALL",
            "media_next": "KEYCODE_MEDIA_NEXT",
            "media_prev": "KEYCODE_MEDIA_PREVIOUS",
            "media_play_pause": "KEYCODE_MEDIA_PLAY_PAUSE",
            "volume_up": "KEYCODE_VOLUME_UP",
            "volume_down": "KEYCODE_VOLUME_DOWN",
        }
        if act in keyevents:
            ok, out = self._run_adb(["shell", "input", "keyevent", keyevents[act]])
            return {"ok": ok, "action": act, "output": out}

        if act == "open_app" and tgt:
            pkg = ANDROID_APP_PACKAGES.get(tgt.lower(), tgt)
            ok, out = self._run_adb(["shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"])
            return {"ok": ok, "app": pkg, "output": out}

        if act == "battery":
            ok, out = self._run_adb(["shell", "dumpsys", "battery"])
            return {"ok": ok, "battery_info": out[:400]}

        return {"ok": False, "error": f"Unknown phone action: {action}"}
