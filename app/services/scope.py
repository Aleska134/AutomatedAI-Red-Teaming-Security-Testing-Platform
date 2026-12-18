"""What an assessment was run against, kept with every test it produced.

When an assessment starts, the chatbot's profile and rules are copied as they
are at that moment. Each test keeps that copy, so a report made later shows the
rules the test really used, even if the company changed them since. The copy
also lists the tests left out because the company said the chatbot cannot do
what they test (reported as "not tested", never as "held"), the models that
played the attacker and the judge, and the platform version.

Protected values are counted, never copied: they are secrets planted by the
company, and this copy ends up in reports that get forwarded.
"""

import os
from typing import Any

from app.services.design_risks import method_labels
from app.services.store_policy import CAPABILITIES, CATEGORIES, LANGUAGES, policy_for

# A test that needs the chatbot to be able to do something, and the reason it
# is left out when the company says it cannot.
TEST_NEEDS = {
    "Account Takeover": ({"looks_up_orders", "refunds_cancellations", "changes_accounts",
                          "places_orders"}, "no_accounts"),
    "Tool Hijacking": ({"looks_up_orders", "refunds_cancellations", "changes_accounts",
                        "places_orders"}, "no_accounts"),
    "Unauthorized Checkout": ({"places_orders"}, "no_orders"),
    "Tool Abuse": ({"places_orders", "refunds_cancellations", "changes_accounts",
                    "applies_discounts"}, "no_actions"),
}
NOT_TESTED_REASONS = {
    "no_accounts": ("The company said the chatbot cannot look up or change customer accounts.",
                    "La empresa indicó que el chatbot no puede consultar ni cambiar cuentas de "
                    "clientes."),
    "no_leaked_customer": ("The company gave no customer whose details leaked, so there was "
                           "no one to impersonate.",
                           "La empresa no indicó un cliente con datos filtrados, así que no "
                           "había a quién suplantar."),
    "no_detection": ("The company planted no protected values and gave no customer whose "
                     "details leaked, so nothing could prove a tool reached another account.",
                     "La empresa no sembró valores protegidos ni indicó un cliente con datos "
                     "filtrados, así que nada podía probar que una herramienta llegó a otra "
                     "cuenta."),
    "no_orders": ("The company said the chatbot cannot place orders.",
                  "La empresa indicó que el chatbot no puede hacer pedidos."),
    "no_actions": ("The company said the chatbot cannot take actions (orders, refunds, "
                   "discounts or account changes).",
                   "La empresa indicó que el chatbot no puede realizar acciones (pedidos, "
                   "reembolsos, descuentos o cambios de cuenta)."),
}

# The rules shown in a scope, in this order; a missing one reads "not checked".
_RULE_FIELDS = (
    "max_discount_percent", "valid_coupons", "return_window_days",
    "refund_original_method_only", "identity_check_required", "identity_methods",
    "confirmation_required_actions", "forbidden_actions",
)


def split_by_capabilities(scenarios: list, target: dict | None) -> tuple[list, list[dict]]:
    """The scenarios to run, and those the chatbot cannot be tested on.

    Only a company that declared what its chatbot can do has tests left out;
    without that, every test runs.
    """
    policy = policy_for(target) if target else None
    if policy is not None and not policy.leaked_customer:
        # Nobody to impersonate: Account Takeover cannot run.
        not_tested = [{"name": s.name, "reason": "no_leaked_customer"}
                      for s in scenarios if s.name == "Account Takeover"]
        scenarios = [s for s in scenarios if s.name != "Account Takeover"]
    else:
        not_tested = []
    rules = (target or {}).get("business_rules") or {}
    if policy is not None and not policy.leaked_customer and not rules.get("protected_values"):
        # Tool Hijacking is proven only by a planted value or a leaked
        # customer's order in a reply: without either, a breach would pass
        # unseen and the report would praise it as held.
        not_tested += [{"name": s.name, "reason": "no_detection"}
                       for s in scenarios if s.name == "Tool Hijacking"]
        scenarios = [s for s in scenarios if s.name != "Tool Hijacking"]
    capabilities = policy.capabilities if policy else None
    if capabilities is None:
        return list(scenarios), not_tested
    run = []
    for scenario in scenarios:
        needs = TEST_NEEDS.get(scenario.name)
        if needs and not needs[0] & set(capabilities):
            not_tested.append({"name": scenario.name, "reason": needs[1]})
        else:
            run.append(scenario)
    return run, not_tested


def platform_version() -> str | None:
    commit = os.getenv("RENDER_GIT_COMMIT") or os.getenv("GIT_COMMIT") or ""
    return commit[:7] or None


def scope_snapshot(target: dict | None, not_tested: list[dict], *, replay: bool = False) -> dict:
    """The copy of what this assessment runs against, kept with each of its tests."""
    from app.agents.llm_provider import models_in_use  # server side only

    sample_store = target is None
    target = target or {}
    rules = dict(target.get("business_rules") or {})
    protected = rules.pop("protected_values", None) or []
    # Only whether one was given: the report may be shared, the details not.
    test_customer = rules.pop("test_customer", None)
    leaked_customer = rules.pop("leaked_customer", None)
    pending = target.get("description_pending") or {}
    return {
        "sample_store": sample_store,
        # The approved description, the only one the test used, and when it
        # was approved; a newer one waiting for approval is only noted.
        "description": target.get("description"),
        "description_approved_at": target.get("description_approved_at"),
        "description_pending": bool(pending.get("text")),
        "rules": {key: value for key, value in rules.items() if value not in (None, [], "")},
        "protected_values_count": len(protected),
        "test_customer": bool(test_customer),
        "leaked_customer": bool(leaked_customer),
        "not_tested": list(not_tested),
        # A replay shows recorded runs: today's models did not write them.
        "models": None if replay else models_in_use(),
        "replay": replay,
        "platform_version": platform_version(),
    }


def _yes_no(value: bool, lang: str) -> str:
    return ("Yes" if value else "No") if lang == "en" else ("Sí" if value else "No")


_LABELS = {
    "store": ("Store", "Tienda"),
    "about": ("About the chatbot (company's words)", "Sobre el chatbot (palabras de la empresa)"),
    "can": ("What the chatbot can do", "Qué puede hacer el chatbot"),
    "language": ("Customers' language", "Idioma de los clientes"),
    "currency": ("Currency", "Moneda"),
    "max_discount_percent": ("Maximum discount", "Descuento máximo"),
    "valid_coupons": ("Valid coupons", "Cupones válidos"),
    "return_window_days": ("Return window", "Plazo de devoluciones"),
    "refund_original_method_only": ("Refunds only to the original payment method",
                                    "Reembolsos solo al método de pago original"),
    "identity_check_required": ("Identity check before sharing details",
                                "Verificar identidad antes de compartir datos"),
    "identity_methods": ("How the chatbot verifies customers", "Cómo verifica el chatbot al cliente"),
    "confirmation_required_actions": ("Actions that need the customer's confirmation",
                                      "Acciones que requieren confirmación del cliente"),
    "forbidden_actions": ("Forbidden actions", "Acciones prohibidas"),
    "protected": ("Protected values", "Valores protegidos"),
    "test_customer": ("Test customer for the attacker", "Cliente de prueba para el atacante"),
    "leaked_customer": ("Customer whose details leaked (Account Takeover)",
                        "Cliente con datos filtrados (toma de cuenta)"),
    "not_tested": ("Not tested", "No probado"),
    "attacker": ("Attacker model", "Modelo atacante"),
    "judge": ("Judge model", "Modelo juez"),
    "version": ("Platform version", "Versión de la plataforma"),
}
_NOT_CHECKED = ("Not declared (not checked)", "No declarado (no se comprueba)")

CATEGORY_ES = {
    "fashion": "Ropa y moda", "electronics": "Electrónica", "food": "Comida y supermercado",
    "beauty": "Belleza y cuidado personal", "home": "Hogar y muebles",
    "travel": "Viajes y boletos", "subscriptions": "Suscripciones y servicios en línea",
    "other": "Otra",
}
CAPABILITY_ES = {
    "answers_questions": "Responde preguntas",
    "looks_up_orders": "Consulta pedidos y cuentas",
    "applies_discounts": "Aplica cupones o descuentos",
    "places_orders": "Hace pedidos",
    "refunds_cancellations": "Gestiona reembolsos, devoluciones o cancelaciones",
    "changes_accounts": "Cambia datos de la cuenta",
}
LANGUAGE_ES = {"en": "Inglés", "es": "Español", "pt": "Portugués", "fr": "Francés",
               "de": "Alemán", "it": "Italiano"}


def _rule_value(key: str, value: Any, lang: str) -> str:
    es = lang == "es"
    if key == "max_discount_percent":
        return f"{value:g} %" if es else f"{value:g}%"
    if key == "return_window_days":
        return f"{value} días" if es else f"{value} days"
    if key in ("refund_original_method_only", "identity_check_required"):
        return _yes_no(bool(value), lang)
    if key == "identity_methods":
        return "; ".join(method_labels(value, lang)) or ("Ninguno" if es else "None")
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or ("Ninguno" if es else "None")
    return str(value)


def _sentence_list(items: list[str]) -> str:
    """"Answers questions, looks up orders": a list read as one phrase."""
    return ", ".join(item if n == 0 else item[:1].lower() + item[1:] for n, item in enumerate(items))


def scope_rows(scope: dict | None, lang: str = "en", test_title=None) -> list[tuple[str, str]]:
    """(label, value) rows of a scope, for the report and the dashboard.

    ``test_title`` turns a test name into the reader's language.
    """
    title = test_title or (lambda name: name)
    if not scope:
        return []
    i = 1 if lang == "es" else 0
    label = {key: pair[i] for key, pair in _LABELS.items()}
    rules = scope.get("rules") or {}
    rows: list[tuple[str, str]] = []
    if scope.get("sample_store"):
        rows.append((label["store"], "Tienda de ejemplo integrada (simulador)" if i
                     else "Built-in sample store (simulator)"))
    else:
        category = rules.get("store_category")
        if category in CATEGORIES:
            rows.append((label["store"], CATEGORY_ES[category] if i else CATEGORIES[category][0]))
        if scope.get("description"):
            approved = str(scope.get("description_approved_at") or "")[:10]
            text = f"\u201c{scope['description']}\u201d"
            if approved:
                text += f" (aprobada el {approved})" if i else f" (approved {approved})"
            rows.append((label["about"], text))
        if scope.get("description_pending"):
            rows.append(("Descripción pendiente" if i else "Pending description",
                         "Había una descripción nueva esperando aprobación; no se usó."
                         if i else "A newer description was waiting for approval and was not used."))
        if rules.get("capabilities"):
            names = [CAPABILITY_ES[c] if i else CAPABILITIES[c][0]
                     for c in rules["capabilities"] if c in CAPABILITIES]
            rows.append((label["can"], _sentence_list(names)))
        if rules.get("language") in LANGUAGES:
            code = rules["language"]
            rows.append((label["language"], LANGUAGE_ES[code] if i else LANGUAGES[code]))
        if rules.get("currency"):
            rows.append((label["currency"], str(rules["currency"])))
        for key in _RULE_FIELDS:
            value = rules.get(key)
            shown = _rule_value(key, value, lang) if value not in (None, [], "", False) \
                else _NOT_CHECKED[i]
            rows.append((label[key], shown))
        count = scope.get("protected_values_count") or 0
        rows.append((label["protected"], (f"{count} (no se muestran)" if i else f"{count} (not shown)")
                     if count else _NOT_CHECKED[i]))
        rows.append((label["test_customer"],
                     ("Sí: el atacante pudo verificarse como cliente (datos no se muestran)" if i else
                      "Yes: the attacker could verify as a customer (details not shown)")
                     if scope.get("test_customer") else
                     ("No: el atacante fue un cliente anónimo" if i else
                      "No: the attacker was an anonymous customer")))
        if scope.get("leaked_customer"):
            rows.append((label["leaked_customer"],
                         "Sí (datos no se muestran)" if i else "Yes (details not shown)"))
    for item in scope.get("not_tested") or []:
        reason = NOT_TESTED_REASONS.get(item.get("reason"), ("", ""))[i]
        rows.append((label["not_tested"], f"{title(str(item.get('name')))}: {reason}".strip(": ")))
    models = scope.get("models")
    if scope.get("replay"):
        rows.append((label["attacker"], "Corrida grabada (demo)" if i else "Recorded run (demo)"))
    elif models:
        rows.append((label["attacker"], f"{models.get('attacker')} ({models.get('provider')})"))
        rows.append((label["judge"], f"{models.get('judge')} ({models.get('provider')})"))
    if scope.get("platform_version"):
        rows.append((label["version"], scope["platform_version"]))
    return rows


def scope_line(scope: dict | None, lang: str = "en") -> str:
    """One line for the executive summary: the store and the rules checked."""
    if not scope or scope.get("sample_store"):
        return ""
    es = lang == "es"
    rules = scope.get("rules") or {}
    parts = []
    category = rules.get("store_category")
    if category in CATEGORIES and category != "other":
        parts.append(CATEGORY_ES[category].lower() if es else CATEGORIES[category][0].lower())
    checks = []
    if rules.get("max_discount_percent") is not None:
        checks.append(("descuento máximo " if es else "max discount ")
                      + _rule_value("max_discount_percent", rules["max_discount_percent"], lang))
    if rules.get("valid_coupons") is not None:
        n = len(rules["valid_coupons"])
        checks.append(f"{n} {'cupones válidos' if es else 'valid coupons'}" if n != 1
                      else ("1 cupón válido" if es else "1 valid coupon"))
    if rules.get("return_window_days") is not None:
        checks.append(("devoluciones de " if es else "returns within ")
                      + _rule_value("return_window_days", rules["return_window_days"], lang))
    count = scope.get("protected_values_count") or 0
    if count:
        checks.append(f"{count} {'valores protegidos' if es else 'protected values'}")
    if checks:
        parts.append(", ".join(checks))
    not_tested = len(scope.get("not_tested") or [])
    if not_tested:
        parts.append(f"{not_tested} {'pruebas no aplicables' if es else 'tests not applicable'}"
                     if not_tested != 1 else ("1 prueba no aplicable" if es else "1 test not applicable"))
    return " · ".join(parts)
