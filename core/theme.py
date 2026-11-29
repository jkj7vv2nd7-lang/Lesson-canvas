"""UIテーマ＆デザインスタイルCSS生成: システム/ライト/ダーク × 3デザインプリセット。"""
from __future__ import annotations

COLOR_MODES = ["システム（OS自動）", "ライト", "ダーク"]

DESIGN_STYLES = {
    "🌿 黒板＆チョーク（教育クラシック）": {
        "accent": "#1B6B4A",
        "accent_light": "#2D8A62",
        "light_bg": "#F6F8F5",
        "light_card": "#FFFFFF",
        "light_text": "#1E2923",
        "dark_bg": "#111A16",
        "dark_card": "#1A2821",
        "dark_text": "#EBF2EE",
        "radius": "12px",
    },
    "✨ モダン・グラス（洗練UI）": {
        "accent": "#3B5BDB",
        "accent_light": "#5C7CFA",
        "light_bg": "#F4F6FB",
        "light_card": "#FFFFFF",
        "light_text": "#1A202C",
        "dark_bg": "#0F172A",
        "dark_card": "#1E293B",
        "dark_text": "#F1F5F9",
        "radius": "14px",
    },
    "☀️ 温かみノート（やさしい紙面）": {
        "accent": "#C05621",
        "accent_light": "#DD6B20",
        "light_bg": "#FBF8F3",
        "light_card": "#FFFDF9",
        "light_text": "#2D241E",
        "dark_bg": "#1C1714",
        "dark_card": "#29221E",
        "dark_text": "#F5EFEA",
        "radius": "10px",
    },
}


def build_theme_css(color_mode: str, style_name: str) -> str:
    s = DESIGN_STYLES.get(style_name, list(DESIGN_STYLES.values())[0])
    light_vars = f"""
        --ls-bg: {s['light_bg']};
        --ls-card: {s['light_card']};
        --ls-text: {s['light_text']};
        --ls-border: rgba(0, 0, 0, 0.09);
        --ls-accent: {s['accent']};
        --ls-accent-light: {s['accent_light']};
        --ls-radius: {s['radius']};
    """
    dark_vars = f"""
        --ls-bg: {s['dark_bg']};
        --ls-card: {s['dark_card']};
        --ls-text: {s['dark_text']};
        --ls-border: rgba(255, 255, 255, 0.12);
        --ls-accent: {s['accent_light']};
        --ls-accent-light: {s['accent']};
        --ls-radius: {s['radius']};
    """

    if color_mode == "ダーク":
        root_block = f":root {{ {dark_vars} }}"
    elif color_mode == "ライト":
        root_block = f":root {{ {light_vars} }}"
    else:
        root_block = f":root {{ {light_vars} }}\n@media (prefers-color-scheme: dark) {{ :root {{ {dark_vars} }} }}"

    return f"""<style>
{root_block}
.stApp, [data-testid="stHeader"] {{
    background-color: var(--ls-bg) !important;
    color: var(--ls-text) !important;
}}
[data-testid="stSidebar"] {{
    background-color: var(--ls-card) !important;
    border-right: 1px solid var(--ls-border);
}}
.stMarkdown, .stCaption, label, p, h1, h2, h3, h4, h5 {{
    color: var(--ls-text) !important;
}}
[data-testid="stExpander"], [data-testid="stVerticalBlockBorderWrapper"] {{
    background-color: var(--ls-card) !important;
    border: 1px solid var(--ls-border) !important;
    border-radius: var(--ls-radius) !important;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.04);
}}
.stButton > button[kind="primary"] {{
    background: linear-gradient(135deg, var(--ls-accent), var(--ls-accent-light)) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: var(--ls-radius) !important;
    font-weight: 600 !important;
}}
.stButton > button {{
    border-radius: var(--ls-radius) !important;
    border: 1px solid var(--ls-border) !important;
}}
.stTabs [data-baseweb="tab-list"] {{
    gap: 6px;
    background-color: var(--ls-card);
    padding: 6px;
    border-radius: var(--ls-radius);
    border: 1px solid var(--ls-border);
}}
.stTabs [data-baseweb="tab"] {{
    border-radius: 8px !important;
    padding: 6px 14px !important;
}}
.stTabs [aria-selected="true"] {{
    background-color: var(--ls-accent) !important;
    color: #FFFFFF !important;
}}
</style>"""
