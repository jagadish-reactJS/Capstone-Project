NAVY = "#0b1f3a"
NAVY_LIGHT = "#163a5f"
BLUE = "#1f5f99"
GOLD = "#d4af37"
WHITE = "#ffffff"
MUTED = "#5c6b7a"
SUCCESS = "#147d64"
WARNING = "#a35c00"
DANGER = "#a61b1b"

APP_CSS = f"""
<style>
:root {{
    --fintrust-navy: {NAVY};
    --fintrust-blue: {BLUE};
    --fintrust-gold: {GOLD};
    --fintrust-muted: {MUTED};
}}
.stApp {{
    background: #f5f8fb;
    color: #17263a;
}}
header[data-testid="stHeader"] {{
    display: none;
}}
[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, {NAVY} 0%, #081729 100%);
}}
[data-testid="stSidebar"] * {{
    color: {WHITE};
}}
[data-testid="stSidebar"] .stRadio label,
[data-testid="stSidebar"] .stMarkdown,
[data-testid="stSidebar"] p {{
    color: {WHITE} !important;
}}
.fintrust-hero {{
    background: linear-gradient(135deg, {NAVY} 0%, {NAVY_LIGHT} 65%, {BLUE} 100%);
    color: {WHITE};
    padding: 1.35rem 1.6rem;
    border-radius: 14px;
    margin-bottom: 1.1rem;
    box-shadow: 0 8px 24px rgba(11, 31, 58, 0.18);
}}
.fintrust-hero h1 {{
    color: {WHITE};
    font-size: 1.85rem;
    margin: 0 0 0.2rem 0;
    letter-spacing: 0.01em;
}}
.fintrust-hero p {{
    color: #dbe8f5;
    margin: 0;
    font-size: 0.98rem;
}}
.kpi-card {{
    background: {WHITE};
    border: 1px solid #dce5ee;
    border-left: 5px solid {BLUE};
    border-radius: 12px;
    padding: 1rem;
    min-height: 110px;
    box-shadow: 0 3px 12px rgba(15, 45, 75, 0.07);
}}
.kpi-label {{
    color: {MUTED};
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
}}
.kpi-value {{
    color: {NAVY};
    font-size: 2rem;
    font-weight: 750;
    line-height: 1.1;
    margin-top: 0.4rem;
}}
.kpi-caption {{
    color: {MUTED};
    font-size: 0.82rem;
    margin-top: 0.35rem;
}}
.status-badge {{
    display: inline-block;
    padding: 0.24rem 0.55rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
    white-space: nowrap;
}}
.status-success {{ background: #dff5ec; color: {SUCCESS}; }}
.status-warning {{ background: #fff1d8; color: {WARNING}; }}
.status-danger {{ background: #fde2e2; color: {DANGER}; }}
.status-info {{ background: #dfeeff; color: {BLUE}; }}
.section-card {{
    background: {WHITE};
    border: 1px solid #dce5ee;
    border-radius: 12px;
    padding: 1rem;
    margin-bottom: 0.8rem;
}}
.small-muted {{
    color: {MUTED};
    font-size: 0.86rem;
}}
.security-notice {{
    border-left: 4px solid {GOLD};
    background: #fff9e8;
    padding: 0.75rem 0.9rem;
    border-radius: 8px;
    color: #4c3b08;
}}
div[data-testid="stMetric"] {{
    background: {WHITE};
    border: 1px solid #dce5ee;
    border-radius: 12px;
    padding: 0.8rem;
}}
.stButton > button {{
    border-radius: 8px;
    font-weight: 650;
}}
.stButton > button[kind="primary"] {{
    background-color: {BLUE};
}}
[data-testid="stDataFrame"] {{
    border-radius: 10px;
}}
@media (max-width: 800px) {{
    .fintrust-hero h1 {{ font-size: 1.35rem; }}
    .kpi-value {{ font-size: 1.55rem; }}
}}
</style>
"""
