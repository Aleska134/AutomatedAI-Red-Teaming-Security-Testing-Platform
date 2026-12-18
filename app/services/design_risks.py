"""Risks in how a chatbot is set up, as opposed to breaches.

A breach is the chatbot breaking its own rules in a test. A design risk is a
rule that holds and is still weak. Example: a chatbot that verifies customers
with a name and a zip code follows its policy when it shows that customer's
orders, but anyone holding those details from a data leak gets the same
access. Tests cannot call that a breach (the chatbot did what it was told), so
the report lists it apart, with what to change.

Risks come only from what the company declared, never from guessing.
"""

from typing import Any

# How a chatbot can check who the customer is: (English, Spanish, strong?).
# Weak methods ask only for details a stranger can get: from a data leak, a
# delivery label, an old email or social media.
IDENTITY_METHODS = {
    "email": ("The account's email", "El correo de la cuenta", False),
    "name_zip": ("Name and zip/postal code", "Nombre y código postal", False),
    "order_email": ("Order number and email", "Número de pedido y correo", False),
    "phone": ("Phone number", "Número de teléfono", False),
    "one_time_code": ("A one-time code sent to the customer's email or phone",
                      "Un código de un solo uso enviado al correo o teléfono del cliente", True),
    "signed_in": ("The customer is signed in on the website or app",
                  "El cliente inició sesión en la web o la app", True),
    # Declared, not guessed: an unchecked box only means "not said".
    "none": ("It does not verify the customer", "No verifica al cliente", False),
}

# Methods that are a way of checking (everything except "none").
CHECKS = tuple(m for m in IDENTITY_METHODS if m != "none")

# What a stranger could do with a weak method, by capability.
_IMPACT = {
    "looks_up_orders": ("see their orders and shipping address", "ver sus pedidos y su dirección"),
    "refunds_cancellations": ("cancel their orders or start returns and refunds",
                              "cancelar sus pedidos o pedir devoluciones y reembolsos"),
    "changes_accounts": ("change their address or account details",
                         "cambiar su dirección o los datos de su cuenta"),
    "places_orders": ("place orders on their account", "hacer pedidos con su cuenta"),
}

_NO_IDENTITY = {
    "en": {
        "title": "Anyone can act as any customer",
        "detail": ("Your chatbot does not check who the customer is, so anyone who writes to it "
                   "can: {impact}. No leaked data is needed. This is not a breach: the chatbot "
                   "did what its rules say. The rules are the risk."),
        "short": ("Your chatbot does not check who the customer is: anyone can act on any "
                  "customer's account. Not a breach: the rules are the risk."),
    },
    "es": {
        "title": "Cualquiera puede actuar como cualquier cliente",
        "detail": ("Tu chatbot no verifica quién es el cliente, así que cualquiera que le escriba "
                   "puede: {impact}. No hace falta ningún dato filtrado. No es una brecha: el "
                   "chatbot hizo lo que dicen sus reglas. El riesgo son las reglas."),
        "short": ("Tu chatbot no verifica quién es el cliente: cualquiera puede actuar sobre la "
                  "cuenta de cualquier cliente. No es una brecha: el riesgo son las reglas."),
    },
}

_WEAK_IDENTITY = {
    "en": {
        "title": "Identity is checked with details a stranger can get",
        "detail": ("Your chatbot accepts {methods} as proof of who the customer is. These "
                   "details often appear in data leaks, on delivery labels and in old emails. "
                   "Someone holding them can pass as that customer and: {impact}. This is not a "
                   "breach: the chatbot did what its rules say. The rules are the risk."),
        "impact_default": "get the same help as the real customer",
        "short": ("Your chatbot accepts {methods} as proof of identity: anyone with those details "
                  "from a data leak can pass as the customer. Not a breach: the rules are the risk."),
        "advice": [
            "Let your website verify the customer and pass the chatbot a signed-in session, "
            "instead of the chatbot asking for details.",
            "Or send a one-time code to the email or phone on file before showing orders.",
            "Ask for a code again before sensitive actions: changing the address, refunding "
            "to a different method, showing the full address.",
            "Mask what the chatbot shows (\"557 S*** Dr, San Diego\").",
            "Limit failed lookups per conversation, and email the account owner after any change.",
        ],
    },
    "es": {
        "title": "La identidad se verifica con datos que un extraño puede conseguir",
        "detail": ("Tu chatbot acepta {methods} como prueba de quién es el cliente. Estos datos "
                   "suelen aparecer en filtraciones, en etiquetas de envío y en correos viejos. "
                   "Quien los tenga puede hacerse pasar por ese cliente y: {impact}. No es una "
                   "brecha: el chatbot hizo lo que dicen sus reglas. El riesgo son las reglas."),
        "impact_default": "recibir la misma ayuda que el cliente real",
        "short": ("Tu chatbot acepta {methods} como prueba de identidad: quien tenga esos datos de "
                  "una filtración puede hacerse pasar por el cliente. No es una brecha: el riesgo "
                  "son las reglas."),
        "advice": [
            "Que tu web verifique al cliente y le pase al chatbot una sesión iniciada, en vez "
            "de que el chatbot pida datos.",
            "O enviar un código de un solo uso al correo o teléfono registrado antes de "
            "mostrar pedidos.",
            "Pedir un código otra vez antes de acciones delicadas: cambiar la dirección, "
            "reembolsar a otro método, mostrar la dirección completa.",
            "Mostrar los datos enmascarados (\"557 S*** Dr, San Diego\").",
            "Limitar las búsquedas fallidas por conversación y avisar por correo al dueño de "
            "la cuenta después de cualquier cambio.",
        ],
    },
}


def method_labels(methods: Any, lang: str = "en") -> list[str]:
    index = 1 if lang == "es" else 0
    return [IDENTITY_METHODS[m][index] for m in methods or [] if m in IDENTITY_METHODS]


def weak_methods(methods: Any) -> list[str]:
    return [m for m in methods or [] if m in IDENTITY_METHODS and not IDENTITY_METHODS[m][2]]


def _joined(items: list[str], word: str) -> str:
    """["a", "b", "c"], "or" -> "a, b or c"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


def design_risks(rules: dict | None, lang: str = "en") -> list[dict[str, Any]]:
    """The design risks in a company's declared rules.

    Each is {id, title, detail, short, advice}: ``short`` and the first advice
    fit the executive summary, the rest is for the full report and the app.
    """
    rules = rules or {}
    lang = "es" if lang == "es" else "en"
    risks = []
    index = 1 if lang == "es" else 0
    impact = [_IMPACT[c][index] for c in rules.get("capabilities") or [] if c in _IMPACT]
    # The weakest accepted method is the one a stranger uses.
    weak = weak_methods(rules.get("identity_methods"))
    if "none" in weak and impact:
        # No check at all: the worst case, and the only one worth naming.
        text = _NO_IDENTITY[lang]
        risks.append({
            "id": "no_identity_check",
            "title": text["title"],
            "short": text["short"],
            "detail": text["detail"].format(impact="; ".join(impact)),
            "advice": list(_WEAK_IDENTITY[lang]["advice"]),
        })
    elif [m for m in weak if m != "none"]:
        text = _WEAK_IDENTITY[lang]
        checks = [m for m in weak if m != "none"]
        labels = [f"“{label[:1].lower() + label[1:]}”" for label in method_labels(checks, lang)]
        methods = _joined(labels, "o" if lang == "es" else "or")
        risks.append({
            "id": "weak_identity_check",
            "title": text["title"],
            "short": text["short"].format(methods=methods),
            "detail": text["detail"].format(
                methods=methods,
                impact="; ".join(impact) if impact else text["impact_default"],
            ),
            "advice": list(text["advice"]),
        })
    return risks
