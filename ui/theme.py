"""Deep obsidian OLED glassmorphism design tokens matched to Apple Live Activities."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GlassPalette:
    """Deep obsidian-black Dynamic Island palette with rich semantic accents."""

    # Pure deep obsidian OLED surfaces (matching reference cards)
    surface_top: tuple[int, int, int, int] = (14, 15, 19, 246)
    surface_bottom: tuple[int, int, int, int] = (5, 6, 8, 252)
    card_bg: str = "rgba(255, 255, 255, 0.065)"
    card_bg_hover: str = "rgba(255, 255, 255, 0.12)"
    card_border: str = "rgba(255, 255, 255, 0.085)"

    # Specular glass borders & highlights
    rim_top: tuple[int, int, int, int] = (255, 255, 255, 44)
    rim_bottom: tuple[int, int, int, int] = (255, 255, 255, 14)
    specular_sheen: tuple[int, int, int, int] = (255, 255, 255, 18)
    spotlight_rgba: tuple[int, int, int, int] = (225, 236, 255, 26)
    ambient_glow_rgba: tuple[int, int, int, int] = (130, 175, 255, 36)

    # Typography
    text_primary: str = "#F7F8FA"
    text_secondary: str = "#9EA5B4"
    text_muted: str = "#6B7280"

    # Reference-matched semantic accents
    accent_green: str = "#34D364"     # Battery / Ride / Active ring
    accent_blue: str = "#3B82F6"      # Volume pill / Media / Water ring
    accent_ice: str = "#7AB3FF"       # Waveform / subtle highlight
    accent_amber: str = "#F5B841"     # LEO Orb / Sun / Alert
    accent_orange: str = "#E85D1A"    # Stop button / Mic live
    accent_purple: str = "#8B6DF6"    # Spectrum / System ring
    accent_crimson: str = "#E13B3B"   # Heart / Error / Live badge
    accent_emerald: str = "#34D364"
    accent_coral: str = "#F05D5E"

    # Modern Gradient Mesh Accents (Image 4 reference)
    gradient_violet: str = "#7C3AED"   # Deep royal violet / indigo
    gradient_fuchsia: str = "#D946EF"  # Vibrant electric magenta / fuchsia
    gradient_rose: str = "#F43F5E"     # Radiant ruby / coral rose
    gradient_bg: str = "#080912"       # Deep obsidian midnight canvas

    font_family: str = '"Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, sans-serif'
    font_family_name: str = "Segoe UI Variable Text"


PALETTE = GlassPalette()


def build_glass_stylesheet() -> str:
    """Return global Qt stylesheet for inner obsidian pill controls and typography."""
    p = PALETTE
    return f"""
    QWidget {{
        font-family: {p.font_family};
        color: {p.text_primary};
        background: transparent;
    }}
    QLabel#HeroMetric {{
        font-size: 28px;
        font-weight: 700;
        color: {p.text_primary};
        letter-spacing: -0.5px;
    }}
    QLabel#TitleLabel {{
        font-size: 13px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel#SubtitleLabel {{
        font-size: 11px;
        font-weight: 400;
        color: {p.text_secondary};
    }}
    QLabel#MutedLabel {{
        font-size: 10px;
        font-weight: 500;
        color: {p.text_muted};
    }}
    QLabel#ClockCompact {{
        font-size: 13px;
        font-weight: 600;
        color: {p.text_primary};
        letter-spacing: 0.2px;
    }}
    QLabel#PillCenterLeo {{
        font-size: 11px;
        font-weight: 600;
        color: #E2E8F0;
        letter-spacing: 1.0px;
        padding: 0 4px;
        background: transparent;
    }}
    QLabel#TranscriptLabel {{
        font-size: 13px;
        font-weight: 500;
        color: #E9EDF5;
    }}
    QLabel#PillBadge {{
        background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
            stop: 0 rgba(255, 255, 255, 0.18),
            stop: 1 rgba(255, 255, 255, 0.08));
        border: 1px solid rgba(255, 255, 255, 0.22);
        border-radius: 10px;
        padding: 2px 10px;
        font-size: 10px;
        font-weight: 600;
        color: #F1F5F9;
        letter-spacing: 0.3px;
    }}
    QFrame#SubRowCard {{
        background-color: rgba(12, 14, 22, 0.56);
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 16px;
    }}
    QPushButton#PillActionBtn {{
        background-color: rgba(14, 16, 26, 0.52);
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 14px;
        color: #F1F5F9;
        font-size: 11px;
        font-weight: 500;
        padding: 5px 12px;
    }}
    QPushButton#PillActionBtn:hover {{
        background-color: rgba(255, 255, 255, 0.19);
    }}
    QPushButton#PillActionBtn:pressed {{
        background-color: rgba(255, 255, 255, 0.25);
    }}
    QPushButton#PillActionBtn[active="true"] {{
        background-color: rgba(52, 211, 100, 0.22);
        border-color: rgba(52, 211, 100, 0.55);
        color: #7EF0A3;
    }}
    QPushButton#OrangeActionBtn {{
        background-color: {p.accent_orange};
        border: none;
        border-radius: 14px;
        color: #FFFFFF;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#OrangeActionBtn:hover {{
        background-color: #F46D2E;
    }}
    QPushButton#BlueCircleBtn {{
        background-color: {p.accent_blue};
        border: none;
        border-radius: 16px;
        color: #FFFFFF;
    }}
    QPushButton#BlueCircleBtn:hover {{
        background-color: #5494FF;
    }}
    QPushButton#WhiteCirclePlayBtn {{
        background: qradialgradient(cx: 0.45, cy: 0.35, radius: 0.85, fx: 0.45, fy: 0.35,
            stop: 0 rgba(255, 255, 255, 0.40),
            stop: 0.65 rgba(255, 255, 255, 0.22),
            stop: 1.0 rgba(255, 255, 255, 0.12));
        border: 1.2px solid rgba(255, 255, 255, 0.55);
        border-radius: 17px;
        color: #FFFFFF;
    }}
    QPushButton#WhiteCirclePlayBtn:hover {{
        background: qradialgradient(cx: 0.45, cy: 0.35, radius: 0.85, fx: 0.45, fy: 0.35,
            stop: 0 rgba(255, 255, 255, 0.55),
            stop: 0.65 rgba(255, 255, 255, 0.35),
            stop: 1.0 rgba(255, 255, 255, 0.22));
        border: 1.2px solid rgba(255, 255, 255, 0.80);
    }}
    QPushButton#WhiteCirclePlayBtn:pressed {{
        background: rgba(255, 255, 255, 0.18);
        border: 1.2px solid rgba(255, 255, 255, 0.35);
    }}
    QPushButton#IconButton {{
        background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
            stop: 0 rgba(255, 255, 255, 0.16),
            stop: 1 rgba(255, 255, 255, 0.06));
        border: 1px solid rgba(255, 255, 255, 0.22);
        border-radius: 15px;
        padding: 4px;
    }}
    QPushButton#IconButton:hover {{
        background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
            stop: 0 rgba(255, 255, 255, 0.28),
            stop: 1 rgba(255, 255, 255, 0.12));
        border: 1px solid rgba(255, 255, 255, 0.45);
    }}
    """
