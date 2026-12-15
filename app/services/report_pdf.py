"""PDF versions of the reports, page counts and readable file names.

PDFs come from the same HTML through WeasyPrint, which needs the Pango
system library (``packages.txt`` on Streamlit Cloud, the Dockerfile, or
``brew install pango`` on a Mac). Where it is missing, ``pdf_available()``
is False and callers offer the HTML instead of failing.
"""

import re
from datetime import date
from functools import lru_cache


@lru_cache(maxsize=1)
def pdf_available() -> bool:
    try:
        from weasyprint import HTML

        HTML(string="<p>ok</p>").render()
        return True
    except Exception:  # noqa: BLE001 - missing library or system dependency
        return False


def html_to_pdf(html: str) -> tuple[bytes, int]:
    """Return the PDF bytes and its number of pages."""
    from weasyprint import HTML

    document = HTML(string=html).render()
    return document.write_pdf(), len(document.pages)


_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')

_NAMES = {
    ("summary", "en"): "Security summary",
    ("full", "en"): "Security report (full)",
    ("summary", "es"): "Resumen de seguridad",
    ("full", "es"): "Reporte de seguridad (completo)",
    ("comparison", "en"): "Chatbot comparison (full)",
    ("comparison", "es"): "Comparación de chatbots (completa)",
    ("comparison_summary", "en"): "Chatbot comparison summary",
    ("comparison_summary", "es"): "Resumen de comparación de chatbots",
}


def report_filename(kind: str, chatbot: str | None, day: date, lang: str, ext: str) -> str:
    """'Security summary - Support bot - 2026-11-28.pdf': safe on every OS."""
    base = _NAMES.get((kind, lang), _NAMES[("full", "en")])
    limit = 120 if kind.startswith("comparison") else 60  # two names: "A vs B"
    name = _UNSAFE.sub(" ", chatbot or "").strip()[:limit].strip()
    parts = [base] + ([name] if name else []) + [day.isoformat()]
    return " - ".join(parts) + f".{ext}"
