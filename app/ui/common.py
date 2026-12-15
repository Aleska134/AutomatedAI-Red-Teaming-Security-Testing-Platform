"""Shared API access, cached data loaders and chart styling for every tab."""

import os

import streamlit as st

from app.frontend_auth import (
    api_get,
)

# Optional: URL of a deliberately vulnerable demo chatbot offered on Home for
# first-time users. Leave unset to hide the "try the sample chatbot" button.
SAMPLE_CHATBOT_URL = os.getenv("SAMPLE_CHATBOT_URL", "").strip()

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000/api/v1",
).rstrip("/")



@st.cache_data(ttl=2)  # Cache updates quickly to allow fast iteration
def fetch_all_simulations(_token: str):
    """Queries FastAPI to pull simulation logs visible to the signed-in user.

    The token is part of the cache key so switching accounts refreshes data.
    """
    try:
        response = api_get(API_BASE_URL, "/simulations", timeout=30)
        if response.status_code == 200:
            return response.json().get("data", [])
        return []
    except Exception:
        return []


EXAMPLE_RUNS_KEY = "example_runs"


def split_examples(runs) -> tuple[list, list]:
    """The account's own runs, and the demo's example assessment kept apart.

    A demo starts empty so the visitor sees their own tests appear; the example
    is shown only on request and never counts in the figures.
    """
    own, examples = [], []
    for run in runs or []:
        (examples if isinstance(run, dict) and run.get("example") is True else own).append(run)
    return own, examples


def viewer_timezone():
    """The browser's IANA time zone name, or None when Streamlit cannot tell."""
    try:
        return st.context.timezone
    except Exception:  # noqa: BLE001 - older Streamlit, tests, no browser
        return None


def fetch_targets():
    """Saved chatbots, or [] while the API is unreachable (asleep or down)."""
    try:
        response = api_get(API_BASE_URL, "/targets", timeout=30)
    except Exception:  # noqa: BLE001 - a page must render even without the API
        return []
    return response.json() if response.status_code == 200 else []


def fetch_target_names() -> dict:
    """Chatbot names by target id, so reports never show raw ids."""
    try:
        return {t["target_id"]: t["name"] for t in fetch_targets()}
    except Exception:  # noqa: BLE001 - a report without names is still useful
        return {}


SEVERITY_COLORS = {"CRITICAL": "#b42318", "HIGH": "#ef6820", "MEDIUM": "#f79009", "LOW": "#98a2b3"}


SEVERITY_ICONS = {"critical": "", "high": "", "medium": "", "low": ""}


def style_chart(fig, height=280):
    """Compact, transparent layout shared by every dashboard chart."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, x=0, title_text=""),
        font=dict(size=12),
    )
    return fig
