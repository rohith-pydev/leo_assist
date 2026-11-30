import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  BatteryCharging,
  Bell,
  Check,
  Eye,
  Mic,
  Pause,
  Play,
  Send,
  SkipBack,
  SkipForward,
  Sparkles,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';

declare global {
  interface Window {
    qt?: { webChannelTransport?: unknown };
    QWebChannel?: new (
      transport: unknown,
      callback: (channel: { objects: { bridge: BridgeApi } }) => void
    ) => void;
  }
}

interface BridgeApi {
  stateUpdated?: { connect: (cb: (jsonStr: string) => void) => void };
  onHoverEnter: () => void;
  onHoverLeave: () => void;
  toggleExpand: () => void;
  collapse: () => void;
  setActiveCard: (idx: number) => void;
  activateVoice: () => void;
  sendCommand: (text: string) => void;
  confirmAction: (approved: boolean) => void;
  mediaControl: (action: string) => void;
  setVolume: (level: number) => void;
  toggleMute: () => void;
  setTheme: (mode: string) => void;
  setVoiceGender: (gender: string) => void;
  toggleSetting: (key: string, val: boolean) => void;
  dismissNotification: () => void;
  focusInput: () => void;
  triggerVision: () => void;
}

interface IslandPayload {
  state: 'compact' | 'hover' | 'expanded' | 'interactive' | 'notification' | 'call' | 'charging';
  activeCard: number;
  timeStr: string;
  dateStr: string;
  battery: { available: boolean; percent: number; plugged_in: boolean; status_text: string };
  volume: { available: boolean; level: number; muted: boolean };
  media: {
    available: boolean;
    is_playing: boolean;
    title: string;
    artist: string;
    app_name: string;
    thumbnail_b64?: string;
  };
  lyrics: { has_lyrics: boolean; current_line: string };
  mic: { in_use: boolean };
  camera: { in_use: boolean };
  network: { is_downloading: boolean; speed_str: string };
  leo: {
    connected: boolean;
    state: string;
    status_text: string;
    response_text: string;
    active_tool: string;
    pending_confirmation: string;
  };
  focus?: { active: boolean; label: string; remaining_sec: number; total_sec: number };
  notification?: { title: string; message: string; app_name: string };
  settings: {
    theme_color_mode: string;
    leo_voice_gender: string;
    always_on_top: boolean;
    do_not_disturb: boolean;
    hide_in_fullscreen: boolean;
    start_with_windows: boolean;
  };
}

const DEFAULT_STATE: IslandPayload = {
  state: 'compact',
  activeCard: 1,
  timeStr: '1:10',
  dateStr: 'Sat, Nov 28',
  battery: { available: true, percent: 88, plugged_in: false, status_text: 'On Battery' },
  volume: { available: true, level: 55, muted: false },
  media: { available: false, is_playing: false, title: '', artist: '', app_name: '' },
  lyrics: { has_lyrics: false, current_line: '' },
  mic: { in_use: false },
  camera: { in_use: false },
  network: { is_downloading: false, speed_str: '' },
  leo: {
    connected: true,
    state: 'idle',
    status_text: 'LEO Ready',
    response_text: "Say 'Leo' or type a command",
    active_tool: '',
    pending_confirmation: '',
  },
  settings: {
    theme_color_mode: 'liquid_glass',
    leo_voice_gender: 'male',
    always_on_top: true,
    do_not_disturb: false,
    hide_in_fullscreen: false,
    start_with_windows: false,
  },
};

const LEO_COLORS: Record<string, { color: string; glow: string }> = {
  inactive: { color: '#64748b', glow: 'rgba(100,116,139,0.25)' },
  idle: { color: '#f5b841', glow: 'rgba(245,184,65,0.42)' },
  listening: { color: '#34d364', glow: 'rgba(52,211,100,0.65)' },
  processing: { color: '#fbbf24', glow: 'rgba(251,191,36,0.62)' },
  tool_executing: { color: '#c084fc', glow: 'rgba(192,132,252,0.65)' },
  speaking: { color: '#38bdf8', glow: 'rgba(56,189,248,0.65)' },
  error: { color: '#f43f5e', glow: 'rgba(244,63,94,0.60)' },
};

export function App() {
  const [data, setData] = useState<IslandPayload>(DEFAULT_STATE);
  const [cmdText, setCmdText] = useState('');
  const [tilt, setTilt] = useState<{ rx: number; ry: number; gx: number; gy: number; active: boolean }>({
    rx: 0,
    ry: 0,
    gx: 50,
    gy: 50,
    active: false,
  });
  const bridgeRef = useRef<BridgeApi | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (window.qt?.webChannelTransport && window.QWebChannel) {
      new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
        const b = channel.objects.bridge;
        bridgeRef.current = b;
        b.stateUpdated?.connect((jsonStr: string) => {
          try {
            const parsed = JSON.parse(jsonStr) as IslandPayload;
            setData(parsed);
          } catch {
            // ignore malformed frame
          }
        });
      });
    }
  }, []);

  const b = bridgeRef.current;
  const leoColor = LEO_COLORS[data.leo.state] ?? LEO_COLORS.idle;
  const isLeoActive = ['listening', 'processing', 'tool_executing', 'speaking'].includes(
    data.leo.state
  );
  const hasMedia = Boolean(data.media.available && data.media.title);

  const isExpanded = data.state === 'expanded' || data.state === 'interactive';
  const isNotif = data.state === 'notification';
  const isHover = data.state === 'hover';

  const pillWidth = isExpanded ? 436 : isNotif ? 390 : isHover ? 276 : hasMedia ? 248 : 232;
  const pillHeight = isExpanded ? 214 : isNotif ? 76 : isHover ? 46 : 36;
  const pillRadius = isExpanded ? 32 : isNotif ? 24 : isHover ? 23 : 18;

  const themeClass = `theme-${data.settings.theme_color_mode || 'liquid_glass'}`;

  const submitCommand = (e?: React.FormEvent) => {
    e?.preventDefault();
    const t = cmdText.trim();
    if (!t) return;
    setCmdText('');
    b?.sendCommand(t);
  };

  return (
    <div className="island-stage">
      {/* SVG Gooey Filter for real merging 3D liquid blobs */}
      <svg width="0" height="0" style={{ position: 'absolute' }}>
        <defs>
          <filter id="liquid-goo">
            <feGaussianBlur in="SourceGraphic" stdDeviation="12" result="blur" />
            <feColorMatrix
              in="blur"
              mode="matrix"
              values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -9"
              result="goo"
            />
          </filter>
        </defs>
      </svg>

      {isExpanded && data.settings.theme_color_mode === 'liquid_glass' && (
        <div className="backdrop-spheres">
          <div className="sphere-pink-bl" />
          <div className="sphere-coral-tc" />
          <div className="sphere-violet-tr" />
        </div>
      )}
      <div
        className={`glass-pill ${themeClass}`}
        style={{
          width: `${pillWidth}px`,
          height: `${pillHeight}px`,
          borderRadius: `${pillRadius}px`,
          transform: tilt.active
            ? `perspective(900px) rotateX(${tilt.rx}deg) rotateY(${tilt.ry}deg) scale(1.012)`
            : 'perspective(900px) rotateX(0deg) rotateY(0deg) scale(1)',
          boxShadow: isLeoActive
            ? `0 18px 44px -8px rgba(0,0,0,0.78), 0 0 28px ${leoColor.glow}, inset 0 2px 3px rgba(255,255,255,0.65)`
            : undefined,
        }}
        onMouseEnter={() => b?.onHoverEnter()}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 100;
          const py = ((e.clientY - rect.top) / Math.max(1, rect.height)) * 100;
          const ry = ((px - 50) / 50) * (isExpanded ? 4.5 : 7.0);
          const rx = -((py - 50) / 50) * (isExpanded ? 4.0 : 6.0);
          setTilt({ rx, ry, gx: px, gy: py, active: true });
        }}
        onMouseLeave={() => {
          setTilt((t) => ({ ...t, rx: 0, ry: 0, active: false }));
          b?.onHoverLeave();
        }}
        onClick={(e) => {
          const tag = (e.target as HTMLElement).tagName.toLowerCase();
          if (['button', 'input', 'svg', 'path'].includes(tag)) return;
          if (!isExpanded) b?.toggleExpand();
        }}
        onWheel={(e) => {
          if (!isExpanded) return;
          const next = (data.activeCard + (e.deltaY > 0 ? 1 : -1) + 5) % 5;
          b?.setActiveCard(next);
        }}
      >
        {/* Flowing 3D Liquid Gooey Layer + Cursor Specular Glare */}
        <div
          className="liquid-layer"
          style={{
            animationDuration: isLeoActive ? '3s' : '8s',
          }}
        >
          <div className="liquid-blob liquid-blob-1" />
          <div className="liquid-blob liquid-blob-2" />
          <div className="liquid-blob liquid-blob-3" />
        </div>
        <div
          className="cursor-glare"
          style={{
            opacity: tilt.active ? 1 : 0,
            background: `radial-gradient(circle 130px at ${tilt.gx}% ${tilt.gy}%, rgba(255,255,255,0.28), rgba(255,255,255,0) 70%)`,
          }}
        />
        <div className="glass-noise" />

        <div className="pill-content">
          {/* COMPACT PILL */}
          {!isExpanded && !isHover && !isNotif && (
            <div
              style={{
                height: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '0 13px',
                gap: '8px',
                fontSize: '12px',
                fontWeight: 600,
              }}
            >
              {isLeoActive ? (
                <>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '7px' }}>
                    <span
                      style={{
                        width: 8,
                        height: 8,
                        borderRadius: '50%',
                        background: leoColor.color,
                        boxShadow: `0 0 10px ${leoColor.color}`,
                      }}
                    />
                    <span style={{ color: '#f8fafc', fontSize: '11.5px' }}>
                      {data.leo.status_text.slice(0, 18)}
                    </span>
                  </div>
                  <div className="wave-bars" style={{ color: leoColor.color }}>
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                  </div>
                </>
              ) : data.focus?.active ? (
                <>
                  <span style={{ fontSize: '11.5px', color: '#f472b6', fontWeight: 600 }}>
                    ⏱ {data.focus.label}
                  </span>
                  <span style={{ fontSize: '12px', fontWeight: 700, color: '#f8fafc', fontVariantNumeric: 'tabular-nums' }}>
                    {String(Math.floor(data.focus.remaining_sec / 60)).padStart(2, '0')}:
                    {String(data.focus.remaining_sec % 60).padStart(2, '0')}
                  </span>
                </>
              ) : hasMedia ? (
                <>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '7px', minWidth: 0 }}>
                    <Sparkles size={13} color="#38bdf8" />
                    <span
                      style={{
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        maxWidth: '130px',
                        fontSize: '11.5px',
                      }}
                    >
                      {data.lyrics.has_lyrics && data.lyrics.current_line && data.media.is_playing
                        ? `♪ ${data.lyrics.current_line}`
                        : data.media.title}
                    </span>
                  </div>
                  <div
                    className="wave-bars"
                    style={{ color: '#38bdf8', opacity: data.media.is_playing ? 1 : 0.35 }}
                  >
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                    <span className="wave-bar" />
                  </div>
                </>
              ) : (
                <>
                  <span style={{ fontSize: '12px', fontWeight: 600 }}>{data.timeStr}</span>
                  <span
                    style={{
                      fontSize: '11px',
                      letterSpacing: '0.8px',
                      color: '#e2e8f0',
                      fontWeight: 600,
                    }}
                  >
                    Leo
                  </span>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    {data.mic.in_use && (
                      <span
                        style={{
                          width: 7,
                          height: 7,
                          borderRadius: '50%',
                          background: '#f97316',
                        }}
                      />
                    )}
                    {data.camera.in_use && (
                      <span
                        style={{
                          width: 7,
                          height: 7,
                          borderRadius: '50%',
                          background: '#22c55e',
                        }}
                      />
                    )}
                    <span
                      style={{
                        fontSize: '11px',
                        color: data.battery.plugged_in ? '#4ade80' : '#e2e8f0',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '3px',
                      }}
                    >
                      {data.battery.plugged_in && <BatteryCharging size={12} />}
                      {data.battery.available ? `${data.battery.percent}%` : ''}
                    </span>
                  </div>
                </>
              )}
            </div>
          )}

          {/* HOVER PILL */}
          {isHover && (
            <div
              style={{
                height: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '0 14px',
                gap: '10px',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '9px', minWidth: 0 }}>
                <Sparkles size={16} color={leoColor.color} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: '12px', fontWeight: 600, whiteSpace: 'nowrap' }}>
                    {isLeoActive
                      ? data.leo.status_text
                      : hasMedia
                      ? data.media.title.slice(0, 22)
                      : data.dateStr}
                  </div>
                  <div style={{ fontSize: '10.5px', color: '#cbd5e1' }}>
                    {isLeoActive
                      ? data.leo.response_text.slice(0, 26) || 'LEO Assistant'
                      : hasMedia
                      ? data.media.artist.slice(0, 22)
                      : `${data.battery.percent}% • Click to expand`}
                  </div>
                </div>
              </div>
              <span style={{ fontSize: '10px', color: '#cbd5e1', opacity: 0.8 }}>Expand</span>
            </div>
          )}

          {/* NOTIFICATION BANNER */}
          {isNotif && data.notification && (
            <div
              style={{
                height: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '0 16px',
                gap: '12px',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
                <div
                  className="card-box"
                  style={{
                    width: 36,
                    height: 36,
                    borderRadius: '11px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                  }}
                >
                  <Bell size={16} color="#f472b6" />
                </div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: '12.5px', fontWeight: 600 }}>
                    {data.notification.title}
                  </div>
                  <div
                    style={{
                      fontSize: '11px',
                      color: '#cbd5e1',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      maxWidth: '260px',
                    }}
                  >
                    {data.notification.message}
                  </div>
                </div>
              </div>
              <button
                className="glass-btn"
                style={{ width: 26, height: 26, borderRadius: '50%' }}
                onClick={() => b?.dismissNotification()}
              >
                <X size={13} />
              </button>
            </div>
          )}

          {/* EXPANDED 5-CARD CAROUSEL */}
          {isExpanded && (
            <div
              style={{
                height: '100%',
                display: 'flex',
                flexDirection: 'column',
                padding: '13px 16px 10px',
                gap: '8px',
              }}
            >
              <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
                {/* CARD 0: SYSTEM RINGS */}
                {data.activeCard === 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', height: '100%' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '12.5px', fontWeight: 600 }}>System & Telemetry</span>
                      <span style={{ fontSize: '11px', color: '#cbd5e1' }}>{data.dateStr}</span>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px', flex: 1 }}>
                      <div className="card-box" style={{ padding: '10px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                        <span style={{ fontSize: '10.5px', color: '#cbd5e1' }}>Battery</span>
                        <span style={{ fontSize: '20px', fontWeight: 700, color: '#4ade80' }}>
                          {data.battery.available ? `${data.battery.percent}%` : 'AC'}
                        </span>
                        <span style={{ fontSize: '10px', color: '#94a3b8' }}>{data.battery.status_text}</span>
                      </div>
                      <div className="card-box" style={{ padding: '10px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                        <span style={{ fontSize: '10.5px', color: '#cbd5e1' }}>Volume</span>
                        <span style={{ fontSize: '20px', fontWeight: 700, color: '#60a5fa' }}>
                          {data.volume.muted ? 'Muted' : `${data.volume.level}%`}
                        </span>
                        <span style={{ fontSize: '10px', color: '#94a3b8' }}>Master Audio</span>
                      </div>
                      <div className="card-box" style={{ padding: '10px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                        <span style={{ fontSize: '10.5px', color: '#cbd5e1' }}>Privacy</span>
                        <span style={{ fontSize: '15px', fontWeight: 700, color: data.mic.in_use ? '#fb923c' : '#34d399' }}>
                          {data.mic.in_use ? 'Mic Live' : 'Secure'}
                        </span>
                        <span style={{ fontSize: '10px', color: '#94a3b8' }}>
                          {data.camera.in_use ? 'Cam Active' : 'Cam Idle'}
                        </span>
                      </div>
                    </div>
                  </div>
                )}

                {/* CARD 1: LEO AI ASSISTANT */}
                {data.activeCard === 1 && (
                  <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', height: '100%', gap: '6px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '7px' }}>
                        <span
                          style={{
                            width: 8,
                            height: 8,
                            borderRadius: '50%',
                            background: leoColor.color,
                            boxShadow: `0 0 8px ${leoColor.color}`,
                          }}
                        />
                        <span style={{ fontSize: '12.5px', fontWeight: 600 }}>LEO AI Assistant</span>
                        <span
                          className="card-box"
                          style={{ padding: '2px 8px', fontSize: '10px', borderRadius: '99px', color: '#e2e8f0' }}
                        >
                          {data.leo.status_text}
                        </span>
                      </div>
                      <div
                        className="wave-bars"
                        style={{ color: leoColor.color, opacity: isLeoActive ? 1 : 0.28 }}
                      >
                        <span className="wave-bar" />
                        <span className="wave-bar" />
                        <span className="wave-bar" />
                        <span className="wave-bar" />
                      </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '14px', padding: '2px 0' }}>
                      <div
                        className={`leo-orb ${data.leo.state === 'listening' ? 'listening' : ''}`}
                        style={{
                          background: `radial-gradient(circle at 35% 30%, #ffffff 0%, ${leoColor.color} 55%, #1e1b4b 100%)`,
                          boxShadow: `0 0 24px ${leoColor.glow}`,
                          flexShrink: 0,
                        }}
                        onClick={() => b?.activateVoice()}
                        title="Click to talk to LEO"
                      >
                        <Mic size={20} color="#0f172a" strokeWidth={2.4} />
                      </div>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div
                          style={{
                            fontSize: '12px',
                            color: '#f1f5f9',
                            lineHeight: 1.35,
                            overflow: 'hidden',
                            display: '-webkit-box',
                            WebkitLineClamp: 2,
                            WebkitBoxOrient: 'vertical',
                          }}
                        >
                          {data.leo.pending_confirmation ||
                            (data.leo.active_tool
                              ? `Working: ${data.leo.active_tool}`
                              : data.leo.response_text || "Say 'Leo' or type any command")}
                        </div>
                      </div>
                      {data.leo.pending_confirmation ? (
                        <div style={{ display: 'flex', gap: '6px' }}>
                          <button
                            className="glass-btn active"
                            style={{ padding: '6px 10px' }}
                            onClick={() => b?.confirmAction(true)}
                          >
                            <Check size={13} /> Yes
                          </button>
                          <button
                            className="glass-btn"
                            style={{ padding: '6px 10px', borderColor: 'rgba(244,63,94,0.55)', color: '#fda4af' }}
                            onClick={() => b?.confirmAction(false)}
                          >
                            <X size={13} /> No
                          </button>
                        </div>
                      ) : (
                        <div style={{ display: 'flex', gap: '5px' }}>
                          <button
                            className="glass-btn"
                            title="Look at my screen"
                            style={{ padding: '7px 9px', borderRadius: '14px' }}
                            onClick={() => b?.triggerVision()}
                          >
                            <Eye size={13} />
                          </button>
                          <button
                            className="glass-btn"
                            style={{
                              padding: '7px 14px',
                              background: 'linear-gradient(135deg, #f97316, #ec4899)',
                              border: 'none',
                              borderRadius: '14px',
                            }}
                            onClick={() => b?.activateVoice()}
                          >
                            Talk
                          </button>
                        </div>
                      )}
                    </div>

                    <form onSubmit={submitCommand} style={{ display: 'flex', gap: '6px' }}>
                      <input
                        ref={inputRef}
                        className="glass-input"
                        placeholder="Ask Leo anything (e.g. open whatsapp, check cpu)..."
                        value={cmdText}
                        onMouseDown={() => b?.focusInput()}
                        onChange={(e) => setCmdText(e.target.value)}
                      />
                      <button
                        type="submit"
                        className="glass-btn"
                        style={{ width: 34, height: 30, borderRadius: '15px' }}
                      >
                        <Send size={13} />
                      </button>
                    </form>
                  </div>
                )}

                {/* CARD 2: MEDIA PLAYER */}
                {data.activeCard === 2 && (
                  <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', height: '100%' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '10px' }}>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: '13.5px', fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '300px' }}>
                          {data.media.title || 'No Media Playing'}
                        </div>
                        <div style={{ fontSize: '11px', color: '#cbd5e1' }}>
                          {data.media.artist || 'Windows SMTC'}
                        </div>
                      </div>
                      <span className="card-box" style={{ padding: '3px 9px', fontSize: '10px' }}>
                        {data.media.app_name || 'Idle'}
                      </span>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '14px' }}>
                      <button className="glass-btn" style={{ width: 34, height: 34, borderRadius: '50%' }} onClick={() => b?.mediaControl('previous')}>
                        <SkipBack size={15} />
                      </button>
                      <button
                        className="glass-btn"
                        style={{
                          width: 42,
                          height: 42,
                          borderRadius: '50%',
                          background: 'rgba(255,255,255,0.22)',
                        }}
                        onClick={() => b?.mediaControl('play_pause')}
                      >
                        {data.media.is_playing ? <Pause size={18} /> : <Play size={18} />}
                      </button>
                      <button className="glass-btn" style={{ width: 34, height: 34, borderRadius: '50%' }} onClick={() => b?.mediaControl('next')}>
                        <SkipForward size={15} />
                      </button>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <button className="glass-btn" style={{ width: 28, height: 28 }} onClick={() => b?.toggleMute()}>
                        {data.volume.muted ? <VolumeX size={13} /> : <Volume2 size={13} />}
                      </button>
                      <input
                        type="range"
                        min={0}
                        max={100}
                        value={data.volume.level}
                        onChange={(e) => b?.setVolume(Number(e.target.value))}
                        style={{ flex: 1, accentColor: '#ec4899' }}
                      />
                      <span style={{ fontSize: '11px', width: '32px', textAlign: 'right' }}>{data.volume.level}%</span>
                    </div>
                  </div>
                )}

                {/* CARD 3: ACTIVITY SPECTRUM */}
                {data.activeCard === 3 && (
                  <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', height: '100%' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '12.5px', fontWeight: 600 }}>Live Activity & Network</span>
                      <Activity size={15} color="#a855f7" />
                    </div>
                    <div className="card-box" style={{ padding: '14px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div>
                        <div style={{ fontSize: '11px', color: '#cbd5e1' }}>Network Download</div>
                        <div style={{ fontSize: '20px', fontWeight: 700, color: '#38bdf8' }}>
                          {data.network.is_downloading ? data.network.speed_str : 'Idle'}
                        </div>
                      </div>
                      <div className="wave-bars" style={{ color: '#ec4899', height: '32px' }}>
                        <span className="wave-bar" />
                        <span className="wave-bar" />
                        <span className="wave-bar" />
                        <span className="wave-bar" />
                      </div>
                    </div>
                    <div style={{ fontSize: '11px', color: '#cbd5e1' }}>
                      Scroll wheel or click dots below to switch cards
                    </div>
                  </div>
                )}

                {/* CARD 4: QUICK CONTROLS (THEMES & VOICE) */}
                {data.activeCard === 4 && (
                  <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', height: '100%', gap: '6px' }}>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '6px' }}>
                      {[
                        ['always_on_top', 'On Top', data.settings.always_on_top],
                        ['do_not_disturb', 'DND', data.settings.do_not_disturb],
                        ['hide_in_fullscreen', 'Hide FS', data.settings.hide_in_fullscreen],
                        ['start_with_windows', 'Startup', data.settings.start_with_windows],
                      ].map(([k, label, active]) => (
                        <button
                          key={String(k)}
                          className={`glass-btn ${active ? 'active' : ''}`}
                          style={{ height: 28 }}
                          onClick={() => b?.toggleSetting(String(k), !active)}
                        >
                          {String(label)}
                        </button>
                      ))}
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '5px' }}>
                      {[
                        ['liquid_glass', '💧 Glass'],
                        ['cyber_obsidian', '🌌 Cyber'],
                        ['cosmic_aurora', '🔮 Cosmic'],
                        ['emerald_matrix', '🌿 Matrix'],
                        ['sunset_horizon', '🌅 Sunset'],
                      ].map(([k, label]) => (
                        <button
                          key={k}
                          className={`glass-btn ${data.settings.theme_color_mode === k ? 'active' : ''}`}
                          style={{ height: 26, fontSize: '10px' }}
                          onClick={() => b?.setTheme(k)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      {[
                        ['male', '👦 Male (Charon)'],
                        ['female', '👧 Cute Girl (Leda)'],
                      ].map(([g, label]) => (
                        <button
                          key={g}
                          className={`glass-btn ${data.settings.leo_voice_gender === g ? 'active' : ''}`}
                          style={{ height: 28 }}
                          onClick={() => b?.setVoiceGender(g)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* PAGE DOTS + COLLAPSE */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', position: 'relative', paddingTop: '2px' }}>
                <div style={{ display: 'flex', justifyContent: 'center', gap: '7px' }}>
                  {[0, 1, 2, 3, 4].map((idx) => (
                    <button
                      key={idx}
                      onClick={() => b?.setActiveCard(idx)}
                      style={{
                        width: data.activeCard === idx ? 18 : 6,
                        height: 6,
                        borderRadius: 99,
                        border: 'none',
                        cursor: 'pointer',
                        transition: 'all 0.2s ease',
                        background: data.activeCard === idx ? '#f8fafc' : 'rgba(255,255,255,0.30)',
                      }}
                    />
                  ))}
                </div>
                <button
                  className="glass-btn"
                  title="Collapse"
                  style={{
                    position: 'absolute',
                    right: 0,
                    width: 22,
                    height: 18,
                    borderRadius: 9,
                    fontSize: '10px',
                    opacity: 0.78,
                  }}
                  onClick={() => b?.collapse()}
                >
                  <X size={11} />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default App;
