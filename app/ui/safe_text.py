"""Text from tests, made safe to show in the dashboard.

Summaries and analyses (what went wrong, the AI judge's analysis, finding
cards) hide most of each personal detail, as the reports do. The conversation
keeps it whole: it is the evidence, and the company that owns the chatbot is
who sees it. Neither turns emails or web addresses into links.
"""

import re
from html import escape

from app.services.run_report import highlight_reply, mask_personal_data

# Characters Streamlit's Markdown would read as formatting (bold, links, math,
# colors), escaped so a chatbot's words show exactly as written.
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]<>()#+!|~$:])")
_WORD_JOINER = "⁠"  # invisible; stops a link from being recognized


def _no_autolinks(text: str) -> str:
    return (text.replace("@", "@" + _WORD_JOINER)
                .replace("://", ":" + _WORD_JOINER + "//")
                .replace("www.", "www" + _WORD_JOINER + "."))


def masked_markdown(text) -> str:
    """Analysis text for ``st.markdown``: personal data partly hidden, no links,
    no accidental formatting."""
    masked = mask_personal_data(str(text or ""))
    return _no_autolinks(_MARKDOWN_SPECIAL.sub(r"\\\1", masked))


def conversation_html(run: dict, text, highlight: bool) -> tuple[str, bool]:
    """One message as an HTML block for ``st.markdown(unsafe_allow_html=True)``.

    The text is escaped (the chatbot's words cannot inject anything), the
    evidence is marked in the chatbot's replies, and personal data stays whole.
    Kept in a single <div> with no blank lines, so Markdown leaves it alone.
    """
    text = str(text or "")
    body, hit = highlight_reply(run, text) if highlight else (escape(text), False)
    body = body.replace("\r\n", "\n").replace("\n", "<br>")
    return f"<div class='convo-msg'>{body}</div>", hit
