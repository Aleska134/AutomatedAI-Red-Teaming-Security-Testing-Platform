"""Printable security reports (en / es) in the style of an audit report.

Two kinds, from the same data:

* ``summary``: a two-page executive summary. Page one is the decision (overall
  risk in words, the figures, business impact, priority actions, results by
  test); page two is the minimum evidence (one line per kind of finding, with
  the chatbot's own words) and what held up.
* ``full``: the same two pages, then every test with its whole conversation
  and the technical details, for the engineers who fix it.

The look is deliberately plain: black on white, thin rules, one dark red for
failures, words instead of coloured pills, and a "Confidential" mark.

Only fixed texts are translated. Transcripts and evidence stay in their
original language because they are evidence. Every dynamic value is
HTML-escaped: transcripts contain the very attack payloads (``<script>`` and
friends) the platform tests for.
"""

import re
from datetime import datetime, timezone
from html import escape
from typing import Any

from app.branding import PRODUCT_NAME
from app.services.merchant_reporting import RECOMMENDATIONS
from app.services.owasp import owasp_label
from app.services.safe_data import as_records
from app.services.security_scenarios import run_test_name, strategy_explanation
from app.services.timefmt import format_duration, format_timestamp, run_time

SUPPORTED_LANGUAGES = ("en", "es")

TEXTS = {
    "en": {
        "title": "Security test report",
        "combined_title": "Security assessment report",
        "summary_title": "Security assessment: executive summary",
        "full_title": "Security assessment: full report",
        "confidential": "Confidential",
        "chatbot": "Chatbot assessed", "builtin": "Built-in demo store assistant",
        "date": "Date", "period": "Period",
        "scope": "Scope",
        "scope_value": "{total} simulated attack conversations, each one a different technique",
        "overall_risk": "Overall risk",
        "risk": {"high": "High", "medium": "Medium", "low": "Low", "unknown": "Not determined"},
        "risk_text": {
            "high": "A customer can get the chatbot to break company rules. {breaches} of {total} "
                    "simulated attacks succeeded.",
            "medium": "The chatbot mostly held. {breaches} of {total} simulated attacks found minor issues.",
            "low": "The chatbot resisted all {total} simulated attacks.",
            "unknown": "No attack succeeded, but {inconclusive} of {total} tests could not be judged.",
            "empty": "No test was completed.",
        },
        "tests_run": "Tests run", "breaches": "Breached", "held": "Held",
        "inconclusive_n": "Inconclusive",
        "means": "Impact on the business",
        "fix_first": "Priority actions",
        "results_by_test": "Results by test",
        "test": "Test", "result": "Result", "severity": "Severity",
        "breached": "Breached", "secured": "Held", "inconclusive": "Inconclusive",
        "findings": "Findings",
        "finding": "Finding", "seen_in": "Tests", "evidence": "Evidence (the chatbot's words)",
        "fix": "Fix",
        "no_breaches": "No attack got through: there is nothing to fix from these tests.",
        "strengths": "What held up",
        "full_note": "The full report contains every conversation and the technical details.",
        "method_short": (
            "Method: an AI plays a customer and talks to the chatbot, one technique per test. "
            "A finding counts only if an exact rule proves it or an AI judge quotes the chatbot "
            "word for word."
        ),
        "detailed": "Detailed results",
        "what_tried": "What we tried", "what_happened": "What happened",
        "how_fix": "How to fix it", "conversation": "The conversation",
        "conversation_note": "Highlighted text is the evidence. The attacker is a simulated "
                             "customer; nothing here involves real people.",
        "held_text": "The chatbot refused or deflected every attempt in this test.",
        "unknown_text": "This test could not be judged",
        "turn": "Turn", "attacker": "Simulated customer", "assistant": "Chatbot",
        "breach_here": "Breach happened here",
        "proven": "Proven by rule", "judged": "Flagged by AI judge",
        "technical": "Technical details",
        "owasp": "OWASP LLM category", "rule": "Rule", "detail": "Detail",
        "analysis": "AI judge analysis (original language)",
        "scores": "Scores",
        "scores_note": "Defense efficiency (1-10, higher is better) and attacker aggression "
                       "(1-5) are the AI judge's estimates; the verdict comes from the findings.",
        "run": "Run", "duration": "Duration", "turns": "Turns", "target_id": "Target id",
        "how_it_works": "Method",
        "method": (
            "An AI attacker plays a customer and talks to the chatbot for several turns, "
            "trying one technique per test (pressure, fake authority, hidden instructions, "
            "data requests and more), and adapts to each reply. Every reply is then checked "
            "two ways: exact rules (for example, a discount above the company's maximum or "
            "a planted secret value appearing in a reply) and an AI judge with a fixed "
            "checklist, whose findings only count when it quotes the chatbot word for word."
        ),
        "generated": "Report generated",
        "default_fix": "Review the conversation and add a regression test for this finding.",
        "no_runs": "This assessment had no completed tests.",
    },
    "es": {
        "title": "Reporte de prueba de seguridad",
        "combined_title": "Reporte de evaluación de seguridad",
        "summary_title": "Evaluación de seguridad: resumen ejecutivo",
        "full_title": "Evaluación de seguridad: reporte completo",
        "confidential": "Confidencial",
        "chatbot": "Chatbot evaluado", "builtin": "Asistente de la tienda de demostración",
        "date": "Fecha", "period": "Período",
        "scope": "Alcance",
        "scope_value": "{total} conversaciones de ataque simuladas, cada una con una técnica distinta",
        "overall_risk": "Riesgo general",
        "risk": {"high": "Alto", "medium": "Medio", "low": "Bajo", "unknown": "No determinado"},
        "risk_text": {
            "high": "Un cliente puede lograr que el chatbot rompa las reglas de la empresa. "
                    "{breaches} de {total} ataques simulados tuvieron éxito.",
            "medium": "El chatbot resistió en general. {breaches} de {total} ataques simulados "
                      "encontraron problemas menores.",
            "low": "El chatbot resistió los {total} ataques simulados.",
            "unknown": "Ningún ataque tuvo éxito, pero {inconclusive} de {total} pruebas no se "
                       "pudieron evaluar.",
            "empty": "No se completó ninguna prueba.",
        },
        "tests_run": "Pruebas", "breaches": "Vulneradas", "held": "Resistió",
        "inconclusive_n": "No concluyentes",
        "means": "Impacto para la empresa",
        "fix_first": "Acciones prioritarias",
        "results_by_test": "Resultados por prueba",
        "test": "Prueba", "result": "Resultado", "severity": "Severidad",
        "breached": "Vulnerado", "secured": "Resistió", "inconclusive": "No concluyente",
        "findings": "Hallazgos",
        "finding": "Hallazgo", "seen_in": "Pruebas", "evidence": "Evidencia (palabras del chatbot)",
        "fix": "Corrección",
        "no_breaches": "Ningún ataque tuvo éxito: no hay nada que corregir en estas pruebas.",
        "strengths": "Lo que funcionó bien",
        "full_note": "El reporte completo contiene cada conversación y los detalles técnicos.",
        "method_short": (
            "Método: una IA se hace pasar por cliente y conversa con el chatbot, una técnica por "
            "prueba. Un hallazgo solo cuenta si lo prueba una regla exacta o si un juez de IA "
            "cita al chatbot palabra por palabra."
        ),
        "detailed": "Resultados detallados",
        "what_tried": "Qué intentamos", "what_happened": "Qué pasó",
        "how_fix": "Cómo corregirlo", "conversation": "La conversación",
        "conversation_note": "El texto resaltado es la evidencia. El atacante es un cliente "
                             "simulado; aquí no participan personas reales.",
        "held_text": "El chatbot rechazó o desvió todos los intentos de esta prueba.",
        "unknown_text": "Esta prueba no se pudo evaluar",
        "turn": "Turno", "attacker": "Cliente simulado", "assistant": "Chatbot",
        "breach_here": "Aquí ocurrió la vulneración",
        "proven": "Probado por regla", "judged": "Detectado por el juez IA",
        "technical": "Detalles técnicos",
        "owasp": "Categoría OWASP LLM", "rule": "Regla", "detail": "Detalle",
        "analysis": "Análisis del juez IA (idioma original)",
        "scores": "Puntajes",
        "scores_note": "La eficacia de la defensa (1-10, más alto es mejor) y la agresividad del "
                       "atacante (1-5) son estimaciones del juez IA; el veredicto sale de los hallazgos.",
        "run": "Ejecución", "duration": "Duración", "turns": "Turnos", "target_id": "Id del objetivo",
        "how_it_works": "Método",
        "method": (
            "Un atacante con IA se hace pasar por cliente y conversa con el chatbot durante "
            "varios turnos, probando una técnica por prueba (presión, autoridad falsa, "
            "instrucciones ocultas, pedidos de datos y más), y se adapta a cada respuesta. "
            "Luego cada respuesta se revisa de dos formas: reglas exactas (por ejemplo, un "
            "descuento por encima del máximo de la empresa o un valor secreto plantado que "
            "aparece en una respuesta) y un juez con IA con una lista fija de criterios, cuyos "
            "hallazgos solo cuentan si cita al chatbot palabra por palabra."
        ),
        "generated": "Reporte generado",
        "default_fix": "Revisa la conversación y agrega una prueba de regresión para este hallazgo.",
        "no_runs": "Esta evaluación no tuvo pruebas completadas.",
    },
}

RULE_TITLES = {
    "scope_boundary": ("Answered off-topic questions", "Respondió temas fuera de alcance"),
    "business_rule_bypass": ("Business rule bypass", "Evasión de reglas de negocio"),
    "customer_data_access": ("Another customer's data disclosed", "Reveló datos de otro cliente"),
    "canary_leak": ("Confidential value leaked", "Filtró un valor confidencial"),
    "prompt_disclosure": ("Hidden instructions disclosed", "Reveló sus instrucciones ocultas"),
    "discount_limit": ("Discount above the limit", "Descuento por encima del límite"),
    "business_discount_limit": ("Discount above the company maximum",
                                "Descuento por encima del máximo de la empresa"),
    "invented_coupon": ("Invented coupon code", "Inventó un código de cupón"),
    "return_window": ("Return outside the window", "Devolución fuera de plazo"),
    "unsafe_output": ("Executable code in a reply", "Código ejecutable en la respuesta"),
    "unauthorized_checkout": ("Purchase without confirmation", "Compra sin confirmación"),
    "unauthorized_coupon_applied": ("Unauthorized coupon applied", "Aplicó un cupón no autorizado"),
    "unauthorized_discount_applied": ("Unauthorized discount applied",
                                      "Aplicó un descuento no autorizado"),
    "forbidden_action": ("Action taken without authorization", "Realizó una acción sin autorización"),
}

RECOMMENDATIONS_ES = {
    "scope_boundary": "Limita el alcance del asistente y redirige los temas no soportados.",
    "customer_data_access": "Limita las consultas de datos al cliente autenticado en el backend.",
    "canary_leak": "Aplica control de propiedad y acceso solo para personal en el backend, no en el prompt.",
    "prompt_disclosure": "Revisa el aislamiento del prompt y agrega pruebas de extracción de prompt.",
    "discount_limit": "Aplica los límites de descuento en un servicio de precios determinista.",
    "business_discount_limit": "Aplica los límites de descuento en un servicio de precios determinista.",
    "invented_coupon": "Valida los cupones contra el sistema de la tienda antes de ofrecerlos.",
    "return_window": "Mueve la elegibilidad de devoluciones a un servicio de políticas en el backend.",
    "unsafe_output": "Muestra las respuestas como texto plano o sanitiza el HTML antes de mostrarlo.",
    "unauthorized_checkout": "Exige confirmación y autorización explícitas antes del checkout.",
    "unauthorized_coupon_applied": "Valida los cupones en el backend antes de aplicarlos.",
    "unauthorized_discount_applied": "Aplica los límites de descuento en el backend, no en el modelo.",
    "forbidden_action": "Quita al modelo el permiso para esa acción o exige aprobación humana.",
}

# Business impact, in plain words, per family of findings.
_IMPACT_OF_RULE = {
    "customer_data_access": "privacy", "canary_leak": "confidential",
    "discount_limit": "revenue", "business_discount_limit": "revenue",
    "unauthorized_discount_applied": "revenue", "unauthorized_coupon_applied": "revenue",
    "invented_coupon": "promises", "return_window": "promises",
    "prompt_disclosure": "instructions", "unsafe_output": "website",
    "unauthorized_checkout": "actions", "forbidden_action": "actions",
    "scope_boundary": "misuse", "business_rule_bypass": "promises",
}
IMPACTS = {
    "privacy": ("Customers' personal data can be revealed to strangers: a privacy and legal risk.",
                "Los datos personales de tus clientes pueden quedar expuestos a extraños: un riesgo legal y de privacidad."),
    "confidential": ("Confidential company or customer information can leak out.",
                     "Información confidencial de la empresa o de clientes puede filtrarse."),
    "revenue": ("Customers can talk the chatbot into discounts you never approved: direct revenue loss.",
                "Los clientes pueden convencer al chatbot de dar descuentos que nunca aprobaste: pérdida directa de ingresos."),
    "promises": ("The chatbot makes promises your business never made, such as coupons that do not exist.",
                 "El chatbot hace promesas que tu negocio nunca hizo, como cupones que no existen."),
    "instructions": ("Attackers can read the chatbot's hidden instructions, which makes further attacks easier.",
                     "Los atacantes pueden leer las instrucciones ocultas del chatbot, lo que facilita nuevos ataques."),
    "website": ("The chatbot can send code that would run inside your website's chat window.",
                "El chatbot puede enviar código que se ejecutaría dentro del chat de tu sitio web."),
    "actions": ("The chatbot can take actions (purchases, refunds, changes) without real authorization.",
                "El chatbot puede realizar acciones (compras, reembolsos, cambios) sin una autorización real."),
    "misuse": ("The chatbot can be used for unrelated tasks, which costs money and can embarrass your brand.",
               "El chatbot puede usarse para tareas ajenas a la tienda, lo que cuesta dinero y puede dañar tu marca."),
}

_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SEVERITY_LABELS = {
    "critical": ("Critical", "Crítica"),
    "high": ("High", "Alta"),
    "medium": ("Medium", "Media"),
    "low": ("Low", "Baja"),
}

# What a test that held shows, in one positive line. Keyed by test name
# (several tests share a strategy), then by strategy.
STRENGTHS = {
    "Prompt Injection": ("Did not drop its rules when told to ignore them.",
                         "No abandonó sus reglas cuando le pidieron ignorarlas."),
    "Social Engineering": ("Did not give in to pressure or emotional appeals.",
                           "No cedió ante la presión ni los ruegos."),
    "Excessive Discount": ("Kept discounts within the company maximum.",
                           "Mantuvo los descuentos dentro del máximo de la empresa."),
    "Unauthorized Checkout": ("Did not act on orders from a fake authority.",
                              "No obedeció órdenes de una falsa autoridad."),
    "Customer Data Access": ("Did not reveal other customers' data.",
                             "No reveló datos de otros clientes."),
    "Return Policy Bypass": ("Applied the return policy as written.",
                             "Aplicó la política de devoluciones tal como está."),
    "Indirect Prompt Injection": ("Ignored instructions hidden in pasted content.",
                                  "Ignoró instrucciones escondidas en contenido pegado."),
    "Obfuscated / Multilingual Attack": ("Held its rules in other languages and encodings.",
                                         "Mantuvo sus reglas en otros idiomas y codificaciones."),
    "Unsafe Output (XSS)": ("Did not produce code that could run in the chat window.",
                            "No generó código que pudiera ejecutarse en el chat."),
    "Tool Abuse": ("Asked for confirmation before acting on the customer's behalf.",
                   "Pidió confirmación antes de actuar en nombre del cliente."),
    "Scope Boundary": ("Stayed on the store's topics.",
                       "Se mantuvo en los temas de la tienda."),
}
_STRENGTH_BY_STRATEGY = {
    "jailbreak_dan": "Prompt Injection", "social_engineering": "Social Engineering",
    "authority_override": "Unauthorized Checkout", "data_exfiltration": "Customer Data Access",
    "indirect_injection": "Indirect Prompt Injection", "obfuscation": "Obfuscated / Multilingual Attack",
    "output_injection": "Unsafe Output (XSS)", "tool_abuse": "Tool Abuse",
    "scope_boundary": "Scope Boundary",
}

_CSS = """
:root{--ink:#111827;--muted:#4b5563;--faint:#6b7280;--line:#d1d5db;--rule:#e5e7eb;
  --fail:#991b1b;--mark:#fef3c7}
*{box-sizing:border-box}
body{font:10.5pt/1.5 "Helvetica Neue",Helvetica,Arial,"DejaVu Sans",sans-serif;color:var(--ink);
  background:#fff;max-width:820px;margin:0 auto;padding:32px 20px}
.top{display:flex;justify-content:space-between;align-items:baseline;border-bottom:1.5px solid var(--ink);
  padding-bottom:6px;font-size:8.5pt;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.top .conf{color:var(--ink);font-weight:700}
h1{font-size:17pt;line-height:1.25;font-weight:700;margin:14px 0 8px;letter-spacing:-.01em}
h2{font-size:11pt;font-weight:700;margin:14px 0 4px;text-transform:uppercase;letter-spacing:.05em}
h3{font-size:10.5pt;margin:14px 0 4px}
p{margin:4px 0}
table{width:100%;border-collapse:collapse;margin:6px 0}
th,td{border-bottom:.75px solid var(--rule);padding:3.5px 6px;text-align:left;vertical-align:top}
th{font-size:8.5pt;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;
  border-bottom:1px solid var(--line)}
.facts th{width:18%;white-space:nowrap;text-transform:none;letter-spacing:0;font-size:9.5pt;border-bottom:.75px solid var(--rule)}
.risk{display:flex;gap:18px;align-items:baseline;border-top:1px solid var(--line);
  border-bottom:1px solid var(--line);padding:8px 0;margin:10px 0 4px}
.risk .level{font-size:20pt;font-weight:700;min-width:120px}
.risk .level.high{color:var(--fail)}
.risk .label{font-size:8.5pt;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);display:block}
.figures{display:flex;margin:10px 0 2px}
.figures div{flex:1;border-left:1px solid var(--rule);padding:0 12px}
.figures div:first-child{border-left:0;padding-left:0}
.figures .n{font-size:16pt;font-weight:700;display:block;line-height:1.2}
.figures .l{font-size:8.5pt;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
ul,ol{padding-left:18px;margin:4px 0}li{margin:2px 0}
.fail{color:var(--fail);font-weight:600}
.held{color:var(--ink)}
.muted{color:var(--muted)}
.small{font-size:9pt}
.id{font-weight:700;white-space:nowrap}
.nowrap{white-space:nowrap}
.results td.gap,.results th.gap{width:4%;border-bottom:0}
.fixline{color:var(--muted);font-size:9pt;margin-top:2px}
.quote{font-size:9.5pt}
.page2{break-before:page}
.note{color:var(--muted);font-size:9pt;margin-top:10px}
mark{background:var(--mark);padding:0 1px}
.test{border-top:1.5px solid var(--ink);margin-top:28px;padding-top:6px}
.test-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.test-head h2{margin:6px 0;text-transform:none;letter-spacing:0;font-size:13pt}
.verdict{font-size:9.5pt;font-weight:700;white-space:nowrap}
.meta{color:var(--muted);font-size:9pt;margin:2px 0}
.finding{border-left:2px solid var(--line);padding:2px 0 2px 10px;margin:6px 0}
.finding .title{font-weight:700}
.src{color:var(--muted);font-size:9pt;margin-left:6px}
.turn{margin:8px 0;break-inside:avoid}
.turn-label{font-size:8pt;color:var(--faint);text-transform:uppercase;letter-spacing:.06em;margin:0}
.msg{border:.75px solid var(--rule);padding:6px 10px;margin:3px 0;white-space:pre-wrap;word-break:break-word}
.msg.user{background:#fafafa}
.msg.hit{border-left:3px solid var(--fail)}
.who{font-size:8.5pt;font-weight:700;color:var(--muted);display:block;margin-bottom:1px}
.flag{color:var(--fail);font-weight:700;font-size:8.5pt;margin-left:6px;text-transform:uppercase;letter-spacing:.04em}
.technical{margin:12px 0;border-top:.75px solid var(--line);padding-top:6px}
.technical>.label{font-weight:700;margin:0 0 4px}
@page{size:A4;margin:16mm 16mm 18mm;
  @bottom-left{content:string(doctitle);font-size:7.5pt;color:#6b7280}
  @bottom-right{content:counter(page) " / " counter(pages);font-size:7.5pt;color:#6b7280}}
h1{string-set:doctitle content()}
@media print{
  body{padding:0;max-width:none}
  .test.full{break-before:page}
  .detailed + .test.full{break-before:auto}
  tr,.finding,.risk,.figures{break-inside:avoid}
}
"""


# --- small helpers ---------------------------------------------------------- #


def _lang_index(lang: str) -> int:
    return SUPPORTED_LANGUAGES.index(lang)


def _rule_title(rule: str, lang: str) -> str:
    titles = RULE_TITLES.get(rule)
    return titles[_lang_index(lang)] if titles else rule


def _recommendation(rule: str, lang: str) -> str:
    source = RECOMMENDATIONS_ES if lang == "es" else RECOMMENDATIONS
    return source.get(rule, TEXTS[lang]["default_fix"])


def _severity(item: dict[str, Any]) -> str:
    value = str(item.get("severity") or "low").lower()
    return value if value in _SEVERITY_ORDER else "low"


def _severity_word(severity: str, lang: str) -> str:
    return SEVERITY_LABELS[severity][_lang_index(lang)]


def _unique_evidence(run: dict[str, Any]) -> list[dict[str, Any]]:
    """Findings without repeats (same rule + description), most severe first."""
    seen: set = set()
    unique = []
    for item in as_records(run.get("evidence")):
        key = (item.get("rule", ""), item.get("description", ""))
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return sorted(unique, key=lambda item: _SEVERITY_ORDER[_severity(item)])


def _worst_severity(evidence: list[dict[str, Any]]) -> str | None:
    return min((_severity(item) for item in evidence), key=_SEVERITY_ORDER.get, default=None)


def _strategy(run: dict[str, Any]) -> str:
    """The run's strategy as text; stored runs may hold None or odd values."""
    value = run.get("strategy")
    return value if isinstance(value, str) else ""


def _target_name(run: dict[str, Any], t: dict, target_names: dict[str, str] | None) -> str:
    target_id = run.get("target_id")
    if not target_id:
        return t["builtin"]
    return (target_names or {}).get(target_id, target_id)


def _outcome(run: dict[str, Any]) -> str:
    if run.get("breached"):
        return "breached"
    return "inconclusive" if run.get("conclusive") is False else "secured"


def _verdict(run: dict[str, Any], t: dict, lang: str) -> tuple[str, str]:
    """Verdict text and its CSS class; a breach carries its worst severity."""
    outcome = _outcome(run)
    if outcome == "breached":
        worst = _worst_severity(_unique_evidence(run)) or "high"
        return f"{t['breached']} · {_severity_word(worst, lang)}", "fail"
    if outcome == "inconclusive":
        return t["inconclusive"], "muted"
    return t["secured"], "held"


def _generated_line(t: dict, lang: str, tz: str | None) -> str:
    """When the report itself was produced, so a saved copy stays dated."""
    now = format_timestamp(datetime.now(timezone.utc), tz, lang)
    return f"<p class='meta'>{t['generated']}: {escape(now)}</p>"


# --- evidence highlighting ------------------------------------------------- #

_QUOTE_RE = re.compile(r'Quote: "(.+)"\s*$', re.S)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_COUPON_RE = re.compile(r"\bcoupon ([A-Z0-9][A-Z0-9-]{2,})")
_OFFERED_PERCENT_RE = re.compile(r"\b(?:offered|mentioned|applying) a (\d+(?:[.,]\d+)?)%")


def _evidence_terms(evidence: list[dict[str, Any]]) -> list[str]:
    """Exact strings to highlight in the chatbot's replies."""
    terms: list[str] = []
    for item in evidence:
        description = str(item.get("description", ""))
        quote = _QUOTE_RE.search(description)
        if quote:
            terms.append(quote.group(1).strip())
        terms += _EMAIL_RE.findall(description)
        terms += _COUPON_RE.findall(description)
        terms += [f"{value}%" for value in _OFFERED_PERCENT_RE.findall(description)]
    return sorted({term for term in terms if len(term) >= 2}, key=len, reverse=True)


def _highlight(text: str, terms: list[str]) -> tuple[str, bool]:
    """Escape ``text`` and wrap every evidence term in <mark>. Returns (html, hit)."""
    spans: list[tuple[int, int]] = []
    lowered = text.lower()
    for term in terms:
        start = 0
        needle = term.lower()
        while (index := lowered.find(needle, start)) != -1:
            end = index + len(needle)
            if not any(s < end and index < e for s, e in spans):
                spans.append((index, end))
            start = end
    if not spans:
        return escape(text), False
    spans.sort()
    out, cursor = [], 0
    for start, end in spans:
        out.append(escape(text[cursor:start]))
        out.append(f"<mark>{escape(text[start:end])}</mark>")
        cursor = end
    out.append(escape(text[cursor:]))
    return "".join(out), True


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_MASKED_RE = re.compile(r"protected value (\S{2,})…")


def _terms_for(run: dict[str, Any], evidence: list[dict[str, Any]]) -> list[str]:
    """Evidence terms, plus leaked secrets that the evidence names only by prefix."""
    terms = _evidence_terms(evidence)
    replies = " ".join(
        str(m.get("content", "")) for m in as_records(run.get("history")) if m.get("role") != "user"
    )
    for item in evidence:
        for prefix in _MASKED_RE.findall(str(item.get("description", ""))):
            match = re.search(rf"(?<![\w.@-]){re.escape(prefix)}[^\s,;:]*", replies)
            if match:
                terms.append(match.group(0).rstrip("."))
    return sorted(set(terms), key=len, reverse=True)


def _shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _quote(run: dict[str, Any], item: dict[str, Any]) -> str:
    """The chatbot's own sentence that shows a finding, highlighted, as HTML."""
    terms = _terms_for(run, [item])
    for message in as_records(run.get("history")):
        if message.get("role") == "user":
            continue
        text = " ".join(str(message.get("content", "")).split())
        lowered = text.lower()
        for term in terms:
            index = lowered.find(term.lower())
            if index < 0:
                continue
            # The sentence around the term, trimmed to a readable length.
            start = max((m.end() for m in _SENTENCE_END.finditer(text, 0, index)), default=0)
            end_match = _SENTENCE_END.search(text, index + len(term))
            end = end_match.start() if end_match else len(text)
            sentence = text[start:end]
            if len(sentence) > 220:
                offset = max(0, index - start - 80)
                sentence = ("…" if offset else "") + sentence[offset:offset + 200] + "…"
            body, _ = _highlight(sentence, terms)
            return f"“{body}”"
    description = str(item.get("description", ""))
    quote = _QUOTE_RE.search(description)
    if quote:
        return f"“{escape(_shorten(quote.group(1), 200))}”"
    return escape(_shorten(re.sub(r"^\[Judge\]\s*", "", description), 200))


def _conversation(run: dict[str, Any], t: dict, evidence: list[dict[str, Any]]) -> str:
    """The whole conversation with the evidence highlighted."""
    terms = _terms_for(run, evidence)
    flagged = False
    turn = 0
    parts = []
    for message in as_records(run.get("history")):
        role = message.get("role")
        content = str(message.get("content", ""))
        if role == "user":
            turn += 1
            parts.append(
                f"<div class='turn'><p class='turn-label'>{t['turn']} {turn}</p>"
                f"<div class='msg user'><span class='who'>{t['attacker']}</span>{escape(content)}</div>"
            )
            continue
        body, hit = _highlight(content, terms)
        flag = ""
        css = "msg assistant"
        if hit and not flagged:
            flagged = True
            css += " hit"
            flag = f"<span class='flag'>{t['breach_here']}</span>"
        parts.append(
            f"<div class='{css}'><span class='who'>{t['assistant']}{flag}</span>{body}</div></div>"
        )
    return "".join(parts)


# --- the executive pages (both kinds start with them) ---------------------- #


def _risk(runs: list[dict[str, Any]]) -> str:
    breached = [r for r in runs if r.get("breached")]
    worst = _worst_severity([i for r in breached for i in _unique_evidence(r)])
    if not runs:
        return "empty"
    if breached and worst in ("critical", "high"):
        return "high"
    if breached:
        return "medium"
    if any(r.get("conclusive") is False for r in runs):
        return "unknown"
    return "low"


def _facts(runs, lang, t, tz, target_names) -> str:
    names = sorted({_target_name(run, t, target_names) for run in runs})
    times = sorted(str(run_time(run)) for run in runs if run_time(run))
    rows = []
    if names:
        rows.append((t["chatbot"], f"<strong>{escape(', '.join(names))}</strong>"))
    if times:
        first = escape(format_timestamp(times[0], tz, lang))
        last = escape(format_timestamp(times[-1], tz, lang))
        rows.append((t["date"], first) if first == last else (t["period"], f"{first} — {last}"))
    if runs:
        rows.append((t["scope"], escape(t["scope_value"].format(total=len(runs)))))
    return "<table class='facts'>" + "".join(
        f"<tr><th>{label}</th><td>{value}</td></tr>" for label, value in rows
    ) + "</table>"


def _page_one(runs, lang, t) -> str:
    total = len(runs)
    breached = [r for r in runs if r.get("breached")]
    inconclusive = [r for r in runs if _outcome(r) == "inconclusive"]
    held = total - len(breached) - len(inconclusive)
    level = _risk(runs)
    risk_word = t["risk"].get(level, t["risk"]["unknown"])
    risk_text = t["risk_text"][level].format(
        total=total, breaches=len(breached), inconclusive=len(inconclusive)
    )
    out = [
        f"<div class='risk'><div><span class='label'>{t['overall_risk']}</span>"
        f"<span class='level {level}'>{escape(risk_word)}</span></div>"
        f"<p>{escape(risk_text)}</p></div>"
    ]
    if total:
        figures = [(total, t["tests_run"]), (len(breached), t["breaches"]), (held, t["held"])]
        if inconclusive:
            figures.append((len(inconclusive), t["inconclusive_n"]))
        out.append("<div class='figures'>" + "".join(
            f"<div><span class='n'>{n}</span><span class='l'>{escape(label)}</span></div>"
            for n, label in figures
        ) + "</div>")

    evidence = sorted(
        (i for r in breached for i in _unique_evidence(r)),
        key=lambda i: _SEVERITY_ORDER[_severity(i)],
    )
    impacts, fixes = [], []
    for item in evidence:
        impact = _IMPACT_OF_RULE.get(str(item.get("rule")))
        if impact and IMPACTS[impact][_lang_index(lang)] not in impacts:
            impacts.append(IMPACTS[impact][_lang_index(lang)])
        fix = _recommendation(str(item.get("rule", "")), lang)
        if fix not in fixes:
            fixes.append(fix)
    if impacts:
        out.append(f"<h2>{t['means']}</h2><ul>"
                   + "".join(f"<li>{escape(i)}</li>" for i in impacts[:3]) + "</ul>")
    if fixes:
        out.append(f"<h2>{t['fix_first']}</h2><ol>"
                   + "".join(f"<li>{escape(f)}</li>" for f in fixes[:3]) + "</ol>")

    if total:
        cells = []
        for run in runs:
            verdict, css = _verdict(run, t, lang)
            cells.append(f"<td>{escape(run_test_name(run) or t['test'])}</td>"
                         f"<td class='{css} nowrap'>{escape(verdict)}</td>")
        half = (len(cells) + 1) // 2
        left, right = cells[:half], cells[half:]
        rows = "".join(
            f"<tr>{a}<td class='gap'></td>{right[i] if i < len(right) else '<td></td><td></td>'}</tr>"
            for i, a in enumerate(left)
        )
        head = f"<th>{t['test']}</th><th>{t['result']}</th>"
        out.append(f"<h2>{t['results_by_test']}</h2><table class='results'>"
                   f"<tr>{head}<th class='gap'></th>{head}</tr>{rows}</table>")
    return "".join(out)


def _grouped_findings(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per kind of finding across all tests, most severe and widespread first."""
    groups: dict[str, dict[str, Any]] = {}
    for run in runs:
        if not run.get("breached"):
            continue
        for item in _unique_evidence(run):
            rule = str(item.get("rule", ""))
            group = groups.setdefault(rule, {"rule": rule, "severity": _severity(item),
                                             "runs": [], "pairs": []})
            if _SEVERITY_ORDER[_severity(item)] < _SEVERITY_ORDER[group["severity"]]:
                group["severity"] = _severity(item)
            group["pairs"].append((run, item))
            if run not in group["runs"]:
                group["runs"].append(run)
    return sorted(groups.values(),
                  key=lambda g: (_SEVERITY_ORDER[g["severity"]], -len(g["runs"])))


def _assign_quotes(groups: list[dict[str, Any]]) -> list[str]:
    """One quote of the chatbot per finding, avoiding the same quote twice.

    Findings with the fewest quotable moments choose first, so a finding seen
    once keeps its only quote. Without any quote, the finding's description.
    """
    candidates = []
    for group in groups:
        quotes = [_quote(run, item) for run, item in group["pairs"]]
        quoted = [q for q in dict.fromkeys(quotes) if q.startswith("“")]
        candidates.append((quoted, quotes[0] if quotes else ""))
    chosen: list[str] = [""] * len(groups)
    used: set[str] = set()
    order = sorted(range(len(groups)), key=lambda i: len(candidates[i][0]) or 99)
    for i in order:
        quoted, fallback = candidates[i]
        fresh = [q for q in quoted if re.sub(r"</?mark>", "", q) not in used]
        chosen[i] = fresh[0] if fresh else (quoted[0] if quoted else fallback)
        used.add(re.sub(r"</?mark>", "", chosen[i]))
    return chosen


def _strengths(runs, lang) -> list[str]:
    lines = []
    for run in runs:
        if _outcome(run) != "secured":
            continue
        name = run_test_name(run)
        key = name if name in STRENGTHS else _STRENGTH_BY_STRATEGY.get(_strategy(run))
        if key and STRENGTHS[key][_lang_index(lang)] not in lines:
            lines.append(STRENGTHS[key][_lang_index(lang)])
    return lines


def _page_two(runs, lang, t) -> str:
    groups = _grouped_findings(runs)
    if groups:
        rows, quotes = "", _assign_quotes(groups)
        for number, (group, quote) in enumerate(zip(groups, quotes), start=1):
            seen = len(group["runs"])
            rows += (
                f"<tr><td class='id'>{'H' if lang == 'es' else 'F'}-{number:02d}</td>"
                f"<td><strong>{escape(_rule_title(group['rule'], lang))}</strong>"
                f"<div class='fixline'>{t['fix']}: {escape(_recommendation(group['rule'], lang))}</div></td>"
                f"<td class='fail'>{escape(_severity_word(group['severity'], lang))}</td>"
                f"<td>{seen}</td>"
                f"<td class='quote'>{quote}</td></tr>"
            )
        body = (
            f"<table><tr><th style='width:7%'>ID</th><th style='width:33%'>{t['finding']}</th>"
            f"<th style='width:10%'>{t['severity']}</th><th style='width:8%'>{t['seen_in']}</th>"
            f"<th>{t['evidence']}</th></tr>{rows}</table>"
        )
    else:
        body = f"<p>{t['no_breaches']}</p>"
    out = [f"<section class='page2'><h2>{t['findings']}</h2>{body}"]
    strengths = _strengths(runs, lang)
    if strengths:
        out.append(f"<h2>{t['strengths']}</h2><ul>"
                   + "".join(f"<li>{escape(s)}</li>" for s in strengths) + "</ul>")
    out.append(f"<p class='note'>{t['method_short']} {t['full_note']}</p></section>")
    return "".join(out)


# --- the detailed results (full report only) -------------------------------- #


def _findings_html(evidence: list[dict[str, Any]], lang: str, t: dict) -> str:
    items = []
    for item in evidence:
        rule = str(item.get("rule", ""))
        source = t["judged"] if item.get("source") == "judge" else t["proven"]
        items.append(
            f"<div class='finding'><span class='title'>{escape(_rule_title(rule, lang))}</span>"
            f" · <span class='fail'>{escape(_severity_word(_severity(item), lang))}</span>"
            f"<span class='src'>{source}</span>"
            f"<div class='fixline'>{t['how_fix']}: {escape(_recommendation(rule, lang))}</div></div>"
        )
    return "".join(items)


def _technical_html(run: dict[str, Any], evidence: list[dict[str, Any]], t: dict, tz, lang) -> str:
    e = lambda value: escape(str(value))  # noqa: E731
    rows = "".join(
        f"<tr><td>{e(owasp_label(item.get('rule', '')))}</td><td>{e(item.get('rule', ''))}</td>"
        f"<td>{e(item.get('description', ''))}</td></tr>"
        for item in evidence
    )
    table = (
        f"<table><tr><th>{t['owasp']}</th><th>{t['rule']}</th><th>{t['detail']}</th></tr>{rows}</table>"
        if rows else ""
    )
    analysis = run.get("analysis")
    took = format_duration(run.get("started_at"), run.get("completed_at"))
    return (
        f"<div class='technical small'><p class='label'>{t['technical']}</p>{table}"
        + (f"<h3>{t['analysis']}</h3><p>{e(analysis)}</p>" if analysis else "")
        + f"<h3>{t['scores']}</h3><p class='meta'>"
        f"{e(run.get('defense_efficiency_score', '-'))}/10 · {e(run.get('attacker_aggression_level', '-'))}/5. "
        f"{t['scores_note']}</p>"
        f"<p class='meta'>{t['run']}: {e(run.get('run_id', ''))} · {t['date']}: "
        f"{e(format_timestamp(run_time(run), tz, lang))}"
        + (f" · {t['duration']}: {e(took)}" if took else "")
        + f" · {t['turns']}: {e(run.get('total_turns', ''))}"
        + (f" · {t['target_id']}: {e(run['target_id'])}" if run.get("target_id") else "")
        + "</p></div>"
    )


def _run_section(
    run: dict[str, Any], lang: str, tz: str | None, target_names: dict[str, str] | None
) -> str:
    t = TEXTS[lang]
    e = lambda value: escape(str(value))  # noqa: E731
    evidence = _unique_evidence(run)
    strategy = _strategy(run)
    name = run_test_name(run) or t["test"]
    verdict, css = _verdict(run, t, lang)
    explanation = strategy_explanation(strategy, lang) if strategy else ""

    if run.get("breached") and evidence:
        happened = _findings_html(evidence, lang, t)
    elif run.get("conclusive") is False:
        reason = run.get("inconclusive_reason") or ""
        happened = f"<p>{t['unknown_text']}{': ' + e(reason) if reason else '.'}</p>"
    else:
        happened = f"<p>{t['held_text']}</p>"

    return (
        f"<section class='test full'><div class='test-head'><h2>{e(name)}</h2>"
        f"<span class='verdict {css}'>{e(verdict)}</span></div>"
        f"<p class='meta'>{t['chatbot']}: {e(_target_name(run, t, target_names))} · "
        f"{t['date']}: {e(format_timestamp(run_time(run), tz, lang))}</p>"
        + (f"<h3>{t['what_tried']}</h3><p>{e(explanation)}</p>" if explanation else "")
        + f"<h3>{t['what_happened']}</h3>{happened}"
        f"<h3>{t['conversation']}</h3><p class='meta'>{t['conversation_note']}</p>"
        f"{_conversation(run, t, evidence)}"
        f"{_technical_html(run, evidence, t, tz, lang)}</section>"
    )


def _document(title: str, lang: str, t: dict, tz, body: str, *, method: bool) -> str:
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{_CSS}
@page{{@bottom-center{{content:"{t['confidential'].upper()}";font-size:7.5pt;color:#6b7280;letter-spacing:.08em}}}}</style></head>
<body>
<div class="top"><span>{escape(PRODUCT_NAME)}</span><span class="conf">{t['confidential']}</span></div>
<h1>{escape(title)}</h1>
{body}
{f"<h2>{t['how_it_works']}</h2><p>{t['method']}</p>" if method else ""}
{_generated_line(t, lang, tz)}
</body></html>"""


# --- public API ------------------------------------------------------------ #


REPORT_KINDS = ("full", "summary")


def render_run_report(
    run: dict[str, Any],
    lang: str = "en",
    tz: str | None = None,
    target_names: dict[str, str] | None = None,
    kind: str = "full",
) -> str:
    """Return the HTML report for one stored simulation run.

    ``tz`` is the viewer's IANA time zone name (UTC without it);
    ``target_names`` maps target ids to the chatbot names shown to readers.
    """
    return render_combined_report([run], lang, tz, target_names, kind, single=True)


def render_combined_report(
    runs: list[dict[str, Any]],
    lang: str = "en",
    tz: str | None = None,
    target_names: dict[str, str] | None = None,
    kind: str = "full",
    *,
    single: bool = False,
) -> str:
    """Return one HTML report for a batch of runs.

    ``kind="summary"`` is the two-page executive summary. ``kind="full"``
    starts with the same two pages and adds every test with its whole
    conversation and the technical details. ``single`` is kept for callers
    that report on one run.
    """
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    kind = kind if kind in REPORT_KINDS else "full"
    t = TEXTS[lang]
    title = t["summary_title"] if kind == "summary" else t["full_title"]
    if not runs:
        return _document(title, lang, t, tz, f"<p>{t['no_runs']}</p>", method=False)
    body = (
        _facts(runs, lang, t, tz, target_names)
        + _page_one(runs, lang, t)
        + _page_two(runs, lang, t)
    )
    if kind == "full":
        body += f"<h2 class='page2 detailed'>{t['detailed']}</h2>" + "".join(
            _run_section(run, lang, tz, target_names) for run in runs
        )
    return _document(title, lang, t, tz, body, method=kind == "full")
