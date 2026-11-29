"""Shared visual style for the dashboard, in light and dark mode.

The two palettes live in ``.streamlit/config.toml``. This adds what the theme
cannot express (cards, the sign-in hero) using colors derived from the
current text color (``currentColor``), so every rule works in both modes
without knowing which one is active.

Privacy: nothing here loads from third parties (no web fonts, no analytics),
so visitors' browsers only talk to this app.
"""

import streamlit as st

_CSS = """
<style>
:root {
  --tint: color-mix(in srgb, currentColor 4%, transparent);
  --tint-strong: color-mix(in srgb, currentColor 8%, transparent);
  --hairline: color-mix(in srgb, currentColor 14%, transparent);
  --subtle: color-mix(in srgb, currentColor 65%, transparent);
  --shadow: 0 1px 2px rgba(0,0,0,.05), 0 8px 24px rgba(0,0,0,.07);
}
.stMarkdown, .stMarkdown p, button, input, textarea, label {
  font-family: system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
}
.block-container { padding-top: 2.2rem; max-width: 1180px; }
h1, h2, h3 { letter-spacing: -0.02em; }
h1 { font-weight: 800 !important; }
/* Cards: bordered containers, forms and metrics */
div[data-testid="stVerticalBlockBorderWrapper"], div[data-testid="stForm"],
div[data-testid="stMetric"] {
  background: var(--tint); border: 1px solid var(--hairline) !important;
  border-radius: 16px !important; box-shadow: var(--shadow);
}
div[data-testid="stMetric"] { padding: 14px 16px; }
div[data-testid="stMetricLabel"] p { color: var(--subtle); font-weight: 500; }
/* Buttons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
  border-radius: 10px; font-weight: 600; padding: 0.55rem 1rem;
  transition: transform .06s ease, box-shadow .15s ease;
}
.stButton > button:hover, .stFormSubmitButton > button:hover { transform: translateY(-1px); }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background: linear-gradient(135deg, #4f46e5, #7c3aed); border: none; color: #fff;
  box-shadow: 0 6px 16px rgba(79,70,229,.28);
}
div[data-baseweb="input"], div[data-baseweb="select"] > div, .stTextArea textarea {
  border-radius: 10px !important; border: 1px solid var(--hairline) !important;
}
button[data-baseweb="tab"] p { font-weight: 600; }
section[data-testid="stSidebar"] { border-right: 1px solid var(--hairline); }
/* Signed-in brand bar and status card */
.brand { display:flex; align-items:baseline; gap:10px; font-size:18px;
  padding-bottom:14px; margin-bottom:8px; border-bottom:1px solid var(--hairline); }
.brand span { font-size:13px; color: var(--subtle); }
.status-card { border-radius:18px; padding:22px 24px; margin:6px 0 18px; color:#fff;
  box-shadow:0 10px 30px rgba(0,0,0,.18); }
.status-card .label { font-size:12px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; opacity:.85; }
.status-card .headline { font-size:26px; font-weight:800; letter-spacing:-0.02em; margin:4px 0 6px; }
.status-card .detail { font-size:15px; opacity:.92; }
/* Sign-in hero */
.hero-eyebrow { display:inline-block; font-size:12px; font-weight:700; letter-spacing:.08em;
  text-transform:uppercase; color:#6366f1; background: color-mix(in srgb, #6366f1 14%, transparent);
  padding:4px 10px; border-radius:999px; }
.hero-title { font-size: clamp(30px, 4.4vw, 48px); line-height:1.08; font-weight:800;
  letter-spacing:-0.03em; margin:14px 0 10px; }
.hero-title span { background: linear-gradient(135deg,#6366f1,#db2777);
  -webkit-background-clip:text; background-clip:text; color:transparent; }
.hero-sub { font-size:17px; color: var(--subtle); max-width:640px; margin:0 0 22px; }
.features { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; margin:8px 0 26px; }
.feature { background: var(--tint); border:1px solid var(--hairline); border-radius:16px;
  padding:16px 18px; box-shadow: var(--shadow); }
.feature .icon { font-size:22px; }
.feature .t { font-weight:700; margin:6px 0 2px; }
.feature .d { color: var(--subtle); font-size:14px; line-height:1.45; }
.credit { font-size:12px; color: var(--subtle); opacity:.8; margin-top:28px; }
.credit a { color: inherit; text-decoration: none; border-bottom: 1px dotted currentColor; }
.credit a:hover { opacity: 1; }
</style>
"""


def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def sign_in_hero() -> None:
    """The first thing a visitor sees: what this is and why it matters."""
    st.markdown(
        """
<span class="hero-eyebrow">AI chatbot security testing</span>
<div class="hero-title">Find out if your AI chatbot can be <span>talked into breaking your rules</span>.</div>
<p class="hero-sub">An AI attacker chats with your support bot like a real customer would: it tries
to get unauthorized discounts, other customers' data and hidden instructions. You get a plain-language
report with the evidence and how to fix each problem.</p>
<div class="features">
  <div class="feature"><div class="icon">🎭</div><div class="t">Attacks like a real customer</div>
    <div class="d">Pressure, fake authority, hidden instructions and other languages, adapting to every reply.</div></div>
  <div class="feature"><div class="icon">🔎</div><div class="t">Proves every finding</div>
    <div class="d">Exact rules and an AI judge that must quote your bot word for word. No guesswork.</div></div>
  <div class="feature"><div class="icon">🛠️</div><div class="t">Tells you how to fix it</div>
    <div class="d">A report anyone can read: what happened, why it matters and what to fix first.</div></div>
</div>
""",
        unsafe_allow_html=True,
    )


CREATOR_NAME = "Aleska P. Braschi"
CREATOR_URL = "https://github.com/Aleska134"


def credit() -> None:
    """A quiet line crediting the creator. Kept out of customer reports."""
    st.markdown(
        f"<div class='credit'>Built by <a href='{CREATOR_URL}' target='_blank' "
        f"rel='noopener'>{CREATOR_NAME} ↗</a></div>",
        unsafe_allow_html=True,
    )
