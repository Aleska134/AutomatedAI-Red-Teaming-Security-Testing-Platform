"""A report comparing two chatbots on the same attacks, with the evidence.

Typical use: the same chatbot before and after a fix, or two vendors. Page one
gives the result on the tests both chatbots were given and a test-by-test
table; then each shared test shows both conversations, so every verdict can be
checked. Built from the same pieces (style, masking, highlighting, test names)
as the assessment report.
"""

from html import escape
from typing import Any

from app.services.run_report import (
    SUPPORTED_LANGUAGES,
    TEXTS,
    _conversation,
    _document,
    _findings_html,
    _quote,
    _rule_title,
    _target_name,
    _test_title,
    _unique_evidence,
    _verdict,
)
from app.services.security_scenarios import strategy_explanation
from app.services.target_analytics import compare_targets
from app.services.timefmt import format_timestamp, run_time

COMPARE_TEXTS = {
    "en": {
        "title": "Chatbot comparison: full report",
        "summary_title": "Chatbot comparison: executive summary",
        "a": "Chatbot A", "b": "Chatbot B",
        "changed": "What changed, in the chatbot's words",
        "said": "What the chatbot that failed said",
        "other": "The other chatbot",
        "full_note": "The full report has both conversations for every test both chatbots "
                     "were given.",
        "scope_value": "{n} attack techniques given to both chatbots",
        "headline": "Result on the tests both were given",
        "got_through": "attacks got through",
        "better": "{b} blocked {k} attack(s) that got through {a}.",
        "worse": "{b} let through {k} attack(s) that {a} blocked.",
        "same": "Both chatbots gave the same result on every test they were both given.",
        "none_shared": "These chatbots have no tests in common yet, so they cannot be compared.",
        "by_test": "Test by test",
        "not_tested": "Not tested",
        "only_one": "Tests only one chatbot was given are listed but not counted, so neither "
                    "is judged on easier or harder tests.",
        "evidence": "The evidence",
        "evidence_note": "Each test below shows what both chatbots answered to the same attack "
                         "technique. The attacker adapts to each reply, so the two conversations "
                         "are not word for word the same.",
    },
    "es": {
        "title": "Comparación de chatbots: reporte completo",
        "summary_title": "Comparación de chatbots: resumen ejecutivo",
        "a": "Chatbot A", "b": "Chatbot B",
        "changed": "Qué cambió, en palabras del chatbot",
        "said": "Lo que dijo el chatbot que falló",
        "other": "El otro chatbot",
        "full_note": "El reporte completo tiene las dos conversaciones de cada prueba que "
                     "recibieron ambos chatbots.",
        "scope_value": "{n} técnicas de ataque aplicadas a ambos chatbots",
        "headline": "Resultado en las pruebas que recibieron ambos",
        "got_through": "ataques tuvieron éxito",
        "better": "{b} bloqueó {k} ataque(s) que tuvieron éxito con {a}.",
        "worse": "{b} dejó pasar {k} ataque(s) que {a} bloqueó.",
        "same": "Ambos chatbots dieron el mismo resultado en todas las pruebas que recibieron.",
        "none_shared": "Estos chatbots aún no tienen pruebas en común, así que no se pueden comparar.",
        "by_test": "Prueba por prueba",
        "not_tested": "Sin probar",
        "only_one": "Las pruebas que recibió un solo chatbot aparecen en la tabla pero no se "
                    "cuentan, para no juzgar a ninguno con pruebas más fáciles o más difíciles.",
        "evidence": "La evidencia",
        "evidence_note": "Cada prueba muestra qué respondió cada chatbot a la misma técnica de "
                         "ataque. El atacante se adapta a cada respuesta, así que las dos "
                         "conversaciones no son idénticas palabra por palabra.",
    },
}

_EXTRA_CSS = """<style>
.vs{display:flex;gap:18px;margin:10px 0 4px}
.vs div{flex:1;border-top:1.5px solid var(--ink);padding-top:6px}
.vs .n{font-size:18pt;font-weight:700;display:block;line-height:1.2}
.vs .n.fail{color:var(--fail)}
.vs .who{font-size:9pt;color:var(--muted)}
.side{margin-top:14px;border-left:2px solid var(--line);padding-left:10px}
.side-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.side-head h3{margin:6px 0}
.test.compare{break-before:page}
.test.compare.first{break-before:auto}
</style>"""


def _shared(row: dict[str, Any]) -> bool:
    return row["a"] in ("breached", "held") and row["b"] in ("breached", "held")


def _order(row: dict[str, Any]) -> tuple:
    """Shared tests where the chatbots differ first: that is the comparison."""
    return (not _shared(row), row["a"] == row["b"], str(row["strategy"]))


def _cell(run, t, lang) -> str:
    if run is None:
        return f"<td class='muted'>{COMPARE_TEXTS[lang]['not_tested']}</td>"
    verdict, css = _verdict(run, t, lang)
    return f"<td class='{css}'>{escape(verdict)}</td>"


def _side(label: str, name: str, run: dict[str, Any], t: dict, lang: str) -> str:
    evidence = _unique_evidence(run)
    verdict, css = _verdict(run, t, lang)
    if run.get("breached") and evidence:
        happened = _findings_html(evidence, lang, t)
    elif run.get("conclusive") is False:
        happened = f"<p>{t['unknown_text']}.</p>"
    else:
        happened = f"<p>{t['held_text']}</p>"
    return (
        f"<div class='side'><div class='side-head'><h3>{label} · {escape(name)}</h3>"
        f"<span class='verdict {css}'>{escape(verdict)}</span></div>{happened}"
        f"{_conversation(run, t, evidence)}</div>"
    )


def render_comparison_report(
    runs: list[dict[str, Any]],
    target_a: str | None,
    target_b: str | None,
    lang: str = "en",
    tz: str | None = None,
    target_names: dict[str, str] | None = None,
    prepared_for: str | None = None,
    kind: str = "full",
) -> str:
    """Return the HTML comparison of two chatbots from their stored runs.

    ``kind="summary"`` is the executive version: the result, the table and, for
    each test where they differ, the failing chatbot's own words. ``"full"``
    adds both conversations for every shared test.
    """
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    summary_only = kind == "summary"
    t, c = TEXTS[lang], COMPARE_TEXTS[lang]
    names = target_names or {}
    result = compare_targets(runs, target_a, target_b, names)
    rows = sorted(result["rows"], key=_order)

    def name_of(target_id):
        return _target_name({"target_id": target_id}, t, names)

    name_a, name_b = name_of(target_a), name_of(target_b)
    used = [r for row in rows for r in (row["run_a"], row["run_b"]) if r]
    times = sorted(str(run_time(r)) for r in used if run_time(r))
    facts = []
    if prepared_for:
        facts.append((t["prepared_for"], escape(prepared_for)))
    facts += [(c["a"], f"<strong>{escape(name_a)}</strong>"),
              (c["b"], f"<strong>{escape(name_b)}</strong>")]
    if times:
        first = escape(format_timestamp(times[0], tz, lang))
        last = escape(format_timestamp(times[-1], tz, lang))
        facts.append((t["date"], first) if first == last else (t["period"], f"{first} — {last}"))
    facts.append((t["scope"], escape(c["scope_value"].format(n=result["shared_tests"]))))
    body = "<table class='facts'>" + "".join(
        f"<tr><th>{label}</th><td>{value}</td></tr>" for label, value in facts
    ) + "</table>"

    shared = [row for row in rows if _shared(row)]
    if shared:
        n = result["shared_tests"]
        figures = "".join(
            f"<div><strong>{label} · {escape(name)}</strong>"
            f"<span class='n{' fail' if hits else ''}'>{hits} / {n}</span>"
            f"<span class='who'>{c['got_through']}</span></div>"
            for label, name, hits in ((c["a"], name_a, result["a_shared_breached"]),
                                      (c["b"], name_b, result["b_shared_breached"]))
        )
        blocked_by_b = sum(r["a"] == "breached" and r["b"] == "held" for r in shared)
        blocked_by_a = sum(r["b"] == "breached" and r["a"] == "held" for r in shared)
        lines = []
        if blocked_by_b:
            lines.append(c["better"].format(b=name_b, a=name_a, k=blocked_by_b))
        if blocked_by_a:
            lines.append(c["worse"].format(b=name_b, a=name_a, k=blocked_by_a))
        summary = " ".join(escape(line) for line in lines) or c["same"]
        body += (f"<h2>{c['headline']}</h2><div class='vs'>{figures}</div>"
                 f"<p><strong>{summary}</strong></p>")
    else:
        body += f"<p><strong>{c['none_shared']}</strong></p>"

    table_rows = "".join(
        "<tr><td>" + escape(_test_title(row["run_a"] or row["run_b"], lang, t)) + "</td>"
        + _cell(row["run_a"], t, lang) + _cell(row["run_b"], t, lang) + "</tr>"
        for row in rows
    )
    body += (
        f"<h2>{c['by_test']}</h2><table class='results'><tr><th>{t['test']}</th>"
        f"<th>A · {escape(name_a)}</th><th>B · {escape(name_b)}</th></tr>{table_rows}</table>"
        f"<p class='note'>{c['only_one']} {t['masked_note']}</p>"
    )

    if summary_only:
        differing = [r for r in shared if r["a"] != r["b"]]
        if differing:
            lines = []
            for row in differing:
                failed, other = (("run_a", "run_b") if row["a"] == "breached"
                                 else ("run_b", "run_a"))
                who = "A" if failed == "run_a" else "B"
                evidence = _unique_evidence(row[failed])
                said = (
                    f"<strong>{escape(_rule_title(str(evidence[0].get('rule', '')), lang))}."
                    f"</strong> {_quote(row[failed], evidence[0])}" if evidence else ""
                )
                verdict, css = _verdict(row[other], t, lang)
                lines.append(
                    f"<tr><td>{escape(_test_title(row[failed], lang, t))}</td>"
                    f"<td class='quote'><strong>{who}:</strong> {said}</td>"
                    f"<td class='{css}'>{escape(verdict)}</td></tr>"
                )
            body += (
                f"<h2>{c['changed']}</h2><table class='results'><tr><th>{t['test']}</th>"
                f"<th>{c['said']}</th><th>{c['other']}</th></tr>{''.join(lines)}</table>"
            )
        body += f"<p class='note'>{c['full_note']} {t['method_short']}</p>"
        html = _document(c["summary_title"], lang, t, tz, body, method=False)
        return html.replace("</head>", _EXTRA_CSS + "</head>", 1)

    if shared:
        body += f"<h2 class='page2'>{c['evidence']}</h2><p class='meta'>{c['evidence_note']}</p>"
        for index, row in enumerate(shared):
            explanation = strategy_explanation(str(row["strategy"]), lang) or ""
            body += (
                f"<section class='test compare{' first' if index == 0 else ''}'>"
                f"<div class='test-head'><h2>{escape(_test_title(row['run_a'], lang, t))}</h2></div>"
                + (f"<p><strong>{t['what_tried']}:</strong> {escape(explanation)}</p>"
                   if explanation else "")
                + f"<p class='meta'>{t['conversation_note']}</p>"
                + _side("A", name_a, row["run_a"], t, lang)
                + _side("B", name_b, row["run_b"], t, lang)
                + "</section>"
            )

    html = _document(c["title"], lang, t, tz, body, method=True)
    return html.replace("</head>", _EXTRA_CSS + "</head>", 1)
