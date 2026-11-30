"""Custom QPainter renderer for deep obsidian OLED glassmorphism & ambient card wash."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from ui.theme import PALETTE

_GRAIN_TILE: QPixmap | None = None


def _get_frosted_grain_tile() -> QPixmap:
    """Create a cached 128x128 ultra-fine frosted satin glass micro-texture."""
    global _GRAIN_TILE
    if _GRAIN_TILE is not None:
        return _GRAIN_TILE
    import random
    rng = random.Random(42)
    img = QImage(128, 128, QImage.Format.Format_ARGB32)
    for y in range(128):
        for x in range(128):
            v = 255 if rng.random() > 0.5 else 0
            a = rng.randint(1, 4)
            img.setPixelColor(x, y, QColor(v, v, v, a))
    _GRAIN_TILE = QPixmap.fromImage(img)
    return _GRAIN_TILE


@dataclass
class GlassRenderParams:
    """Immutable snapshot of visual parameters for a single paint frame."""

    pill_rect: QRectF
    corner_radius: float
    glass_opacity: float
    glow_intensity: float
    breath_phase: float  # 0.0 .. 1.0
    cursor_pos: QPointF | None
    enable_spotlight: bool
    theme_mode: str = "cyber_obsidian"
    accent_color: QColor | None = None
    card_wash_color: QColor | None = None
    leo_active_phase: float = 0.0
    glow_pulse: float = 0.0       # 0.0 .. 1.0 for click / notification flash
    shimmer_phase: float = -1.0   # -0.4 .. 1.4 for sweeping diagonal light splash


THEME_PALETTES = {
    "liquid_glass": {
        "name": "Pure Liquid Glass",
        "base_top": QColor(36, 38, 46, 226),
        "base_mid": QColor(22, 24, 31, 234),
        "base_bot": QColor(14, 15, 20, 242),
        "aurora_left": QColor(255, 58, 128, 122),   # Silky Hot Pink / Coral (bottom-left)
        "aurora_left_mid": QColor(251, 113, 133, 52),
        "aurora_right": QColor(192, 46, 214, 132),  # Silky Electric Magenta / Violet (top-right)
        "aurora_right_mid": QColor(147, 51, 234, 60),
        "core": QColor(255, 95, 109, 44),           # Subtle warm coral highlight
        "rim_left": QColor(255, 255, 255),
        "rim_right": QColor(232, 121, 249),
        "glow_base": QColor(236, 72, 153),
        "frosted_grain": True,
    },
    "cyber_obsidian": {
        "name": "Cyber Obsidian",
        "base_top": QColor(10, 13, 20, 254),
        "base_mid": QColor(6, 8, 13, 255),
        "base_bot": QColor(3, 4, 7, 255),
        "aurora_left": QColor(14, 165, 233, 62),    # Electric Cyan #0EA5E9
        "aurora_left_mid": QColor(6, 182, 212, 34),
        "aurora_right": QColor(139, 92, 246, 68),   # Royal Violet #8B5CF6
        "aurora_right_mid": QColor(99, 102, 241, 38),
        "core": QColor(99, 102, 241, 30),
        "rim_left": QColor(56, 189, 248),
        "rim_right": QColor(168, 85, 247),
        "glow_base": QColor(60, 160, 255),
    },
    "cosmic_aurora": {
        "name": "Cosmic Aurora",
        "base_top": QColor(15, 9, 26, 254),
        "base_mid": QColor(10, 5, 18, 255),
        "base_bot": QColor(5, 2, 9, 255),
        "aurora_left": QColor(236, 72, 153, 68),   # Neon Pink / Magenta #EC4899
        "aurora_left_mid": QColor(244, 63, 94, 38),
        "aurora_right": QColor(147, 51, 234, 72),  # Electric Purple #9333EA
        "aurora_right_mid": QColor(124, 58, 237, 42),
        "core": QColor(192, 38, 211, 34),
        "rim_left": QColor(244, 114, 182),
        "rim_right": QColor(192, 132, 252),
        "glow_base": QColor(236, 72, 153),
    },
    "emerald_matrix": {
        "name": "Emerald Matrix",
        "base_top": QColor(6, 18, 14, 254),
        "base_mid": QColor(4, 12, 9, 255),
        "base_bot": QColor(2, 6, 5, 255),
        "aurora_left": QColor(16, 185, 129, 65),   # Mint Jade #10B981
        "aurora_left_mid": QColor(52, 211, 153, 36),
        "aurora_right": QColor(20, 184, 166, 68),  # Cyber Teal #14B8A6
        "aurora_right_mid": QColor(6, 182, 212, 38),
        "core": QColor(16, 185, 129, 32),
        "rim_left": QColor(52, 211, 153),
        "rim_right": QColor(45, 212, 191),
        "glow_base": QColor(16, 185, 129),
    },
    "sunset_horizon": {
        "name": "Sunset Horizon",
        "base_top": QColor(22, 11, 9, 254),
        "base_mid": QColor(15, 7, 5, 255),
        "base_bot": QColor(8, 3, 3, 255),
        "aurora_left": QColor(245, 158, 11, 68),   # Solar Amber #F59E0B
        "aurora_left_mid": QColor(251, 191, 36, 38),
        "aurora_right": QColor(244, 63, 94, 68),   # Coral Rose #F43F5E
        "aurora_right_mid": QColor(225, 29, 72, 38),
        "core": QColor(234, 88, 12, 32),
        "rim_left": QColor(251, 191, 36),
        "rim_right": QColor(251, 113, 133),
        "glow_base": QColor(245, 158, 11),
    },
}


def paint_glass_pill(painter: QPainter, params: GlassRenderParams) -> None:
    """Render the deep obsidian Dynamic Island shell with razor-sharp glass, glow aura, and light sweep."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    theme = THEME_PALETTES.get(params.theme_mode, THEME_PALETTES["cyber_obsidian"])
    rect = params.pill_rect
    radius = min(params.corner_radius, rect.height() / 2.0, rect.width() / 2.0)

    # 1. Radiant luminous glow aura (active on click, hover, or notification)
    pulse = max(0.0, min(1.0, params.glow_pulse))
    effective_glow = max(params.glow_intensity * 0.45, pulse)
    if effective_glow > 0.05:
        glow_base = params.accent_color or theme.get("glow_base", QColor(60, 160, 255))
        spread = 3.0 + 7.0 * pulse
        glow_rect = rect.adjusted(-spread, -spread, spread, spread)
        glow_grad = QRadialGradient(rect.center(), max(rect.width(), rect.height()) * 0.65)
        glow_alpha = int(effective_glow * (180 if pulse > 0.1 else 50))
        glow_grad.setColorAt(0.0, QColor(glow_base.red(), glow_base.green(), glow_base.blue(), glow_alpha))
        glow_grad.setColorAt(0.65, QColor(glow_base.red(), glow_base.green(), glow_base.blue(), int(glow_alpha * 0.35)))
        glow_grad.setColorAt(1.0, QColor(glow_base.red(), glow_base.green(), glow_base.blue(), 0))
        glow_path = QPainterPath()
        glow_path.addRoundedRect(glow_rect, radius + spread, radius + spread)
        painter.fillPath(glow_path, glow_grad)

    # 2. 3D Elevated Drop Shadow + Main glass capsule base
    shadow_path = QPainterPath()
    shadow_path.addRoundedRect(rect.adjusted(-1.0, 2.0, 1.0, 5.0), radius + 1.0, radius + 1.0)
    painter.fillPath(shadow_path, QColor(0, 0, 0, 115))

    clip_path = QPainterPath()
    clip_path.addRoundedRect(rect, radius, radius)

    # Pure OLED Obsidian Base: Velvety deep pitch
    body_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    body_grad.setColorAt(0.0, theme["base_top"])
    body_grad.setColorAt(0.5, theme["base_mid"])
    body_grad.setColorAt(1.0, theme["base_bot"])
    painter.fillPath(clip_path, body_grad)

    # Clip internal reflections, live aurora fluid mesh, ambient wash, and shimmer splash
    painter.save()
    painter.setClipPath(clip_path)

    # 3. Live Cyber Obsidian & Liquid Aurora Background Animation
    wave_angle = params.breath_phase * 2.0 * math.pi
    wave_drift_x = math.sin(wave_angle) * (rect.width() * 0.10)
    wave_drift_y = math.cos(wave_angle * 1.3) * (rect.height() * 0.22)

    # A. Left-Center Floating Aurora Wave (Theme Accent 1)
    cyan_x = rect.left() + rect.width() * 0.30 + wave_drift_x
    cyan_y = rect.top() + rect.height() * 0.50 + wave_drift_y
    cyan_r = max(rect.width() * 0.58, rect.height() * 2.2)
    cyan_grad = QRadialGradient(QPointF(cyan_x, cyan_y), cyan_r)
    cyan_grad.setColorAt(0.0, theme["aurora_left"])
    cyan_grad.setColorAt(0.35, theme["aurora_left_mid"])
    cyan_grad.setColorAt(0.70, QColor(theme["aurora_left"].red() // 4, theme["aurora_left"].green() // 4, theme["aurora_left"].blue() // 4, 12))
    cyan_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(rect, cyan_grad)

    # B. Right-Center Floating Aurora Wave (Theme Accent 2)
    violet_x = rect.left() + rect.width() * 0.70 - wave_drift_x
    violet_y = rect.top() + rect.height() * 0.50 - wave_drift_y
    violet_r = max(rect.width() * 0.58, rect.height() * 2.2)
    violet_grad = QRadialGradient(QPointF(violet_x, violet_y), violet_r)
    violet_grad.setColorAt(0.0, theme["aurora_right"])
    violet_grad.setColorAt(0.35, theme["aurora_right_mid"])
    violet_grad.setColorAt(0.70, QColor(theme["aurora_right"].red() // 4, theme["aurora_right"].green() // 4, theme["aurora_right"].blue() // 4, 14))
    violet_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(rect, violet_grad)

    # C. Center Cosmic Core Pulse
    core_x = rect.center().x() + (rect.width() * 0.04 * math.sin(wave_angle * 1.8))
    core_y = rect.center().y()
    core_r = max(rect.width() * 0.45, rect.height() * 1.8)
    core_grad = QRadialGradient(QPointF(core_x, core_y), core_r)
    core_grad.setColorAt(0.0, theme["core"])
    core_grad.setColorAt(0.55, QColor(theme["core"].red() // 3, theme["core"].green() // 3, theme["core"].blue() // 3, 10))
    core_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(rect, core_grad)

    # D. App-specific accent overlay (e.g. WhatsApp green, Discord blurple, album art)
    if params.accent_color is not None:
        c1 = params.accent_color
        r1, g1, b1 = c1.red(), c1.green(), c1.blue()
        app_grad = QRadialGradient(rect.center(), rect.width() * 0.60)
        app_grad.setColorAt(0.0, QColor(r1, g1, b1, 60))
        app_grad.setColorAt(0.55, QColor(r1, g1, b1, 20))
        app_grad.setColorAt(1.0, QColor(r1, g1, b1, 0))
        painter.fillRect(rect, app_grad)
    elif params.card_wash_color is not None:
        c1 = params.card_wash_color
        r1, g1, b1 = c1.red(), c1.green(), c1.blue()
        app_grad = QRadialGradient(rect.center(), rect.width() * 0.60)
        app_grad.setColorAt(0.0, QColor(r1, g1, b1, 60))
        app_grad.setColorAt(0.55, QColor(r1, g1, b1, 20))
        app_grad.setColorAt(1.0, QColor(r1, g1, b1, 0))
        painter.fillRect(rect, app_grad)

    # E. Frosted matte glass grain (for Liquid Glassmorphism reference look)
    if theme.get("frosted_grain"):
        painter.drawTiledPixmap(rect, _get_frosted_grain_tile())

    # F. Living Horizontal Light Drift (Subtle undulating specular wave)
    flow_x = rect.left() + rect.width() * (0.15 + 0.70 * (0.5 + 0.5 * math.sin(wave_angle * 0.9)))
    flow_grad = QLinearGradient(flow_x - 65, rect.top(), flow_x + 65, rect.bottom())
    flow_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
    flow_grad.setColorAt(0.5, QColor(186, 230, 253, int(14 + 8 * math.sin(wave_angle * 1.5))))
    flow_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillRect(rect, flow_grad)

    # 4. Top subtle specular glass lens highlight
    sheen_h = min(rect.height() * 0.45, 24.0)
    sheen_rect = QRectF(rect.left(), rect.top(), rect.width(), sheen_h)
    sheen_grad = QLinearGradient(sheen_rect.topLeft(), sheen_rect.bottomLeft())
    sheen_grad.setColorAt(0.0, QColor(255, 255, 255, 22))
    sheen_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillRect(sheen_rect, sheen_grad)

    # 5. Cursor spotlight
    if params.enable_spotlight and params.cursor_pos is not None:
        spot_radius = max(60.0, min(rect.width() * 0.35, 120.0))
        spot = QRadialGradient(params.cursor_pos, spot_radius)
        spot.setColorAt(0.0, QColor(220, 235, 255, 30))
        spot.setColorAt(0.6, QColor(220, 235, 255, 8))
        spot.setColorAt(1.0, QColor(220, 235, 255, 0))
        painter.fillRect(rect, spot)

    # 6. Sweeping liquid specular shining splash wave (on click & notification)
    if params.shimmer_phase > -0.4 and params.shimmer_phase < 1.4:
        shine_x = rect.left() + rect.width() * params.shimmer_phase
        beam_w = max(40.0, rect.width() * 0.32)
        beam_grad = QLinearGradient(shine_x - beam_w, rect.top(), shine_x + beam_w, rect.bottom())
        beam_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
        beam_grad.setColorAt(0.42, QColor(255, 255, 255, int(110 * pulse)))
        beam_grad.setColorAt(0.50, QColor(255, 255, 255, int(230 * pulse)))
        beam_grad.setColorAt(0.58, QColor(190, 235, 255, int(150 * pulse)))
        beam_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, beam_grad)

    painter.restore()

    # 7. Razor-thin specular glass rim (Apple hairline border)
    border_rect = rect.adjusted(0.5, 0.5, -0.5, -0.5)
    border_path = QPainterPath()
    border_path.addRoundedRect(border_rect, max(1.0, radius - 0.5), max(1.0, radius - 0.5))

    rim_alpha_top = min(255, int(38 + 190 * pulse))
    rim_alpha_bot = min(255, int(12 + 100 * pulse))
    border_grad = QLinearGradient(border_rect.topLeft(), border_rect.bottomRight())
    border_grad.setColorAt(0.0, QColor(theme["rim_left"].red(), theme["rim_left"].green(), theme["rim_left"].blue(), int(rim_alpha_top * 0.75)))
    border_grad.setColorAt(0.40, QColor(255, 255, 255, rim_alpha_top))
    border_grad.setColorAt(0.75, QColor(theme["rim_right"].red(), theme["rim_right"].green(), theme["rim_right"].blue(), int(rim_alpha_top * 0.60)))
    border_grad.setColorAt(1.0, QColor(255, 255, 255, rim_alpha_bot))

    painter.setPen(QPen(border_grad, 1.0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(border_path)

    painter.restore()
