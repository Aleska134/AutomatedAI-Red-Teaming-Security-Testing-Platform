"""Registering, editing and deleting the chatbots (targets) a company tests."""


import json

import streamlit as st

from app.frontend_auth import (
    api_delete,
    api_patch,
    api_post,
    humanize_error,
)
from app.services.design_risks import IDENTITY_METHODS
from app.services.store_policy import CAPABILITIES, CATEGORIES, LANGUAGES
from app.services.timefmt import format_timestamp
from app.ui.common import API_BASE_URL, viewer_timezone


def _split_list(raw):
    """Comma-separated text field -> list of non-empty values."""
    return [item.strip() for item in raw.split(",") if item.strip()]


def _join_list(values):
    """List of values -> comma-separated text for a pre-filled input."""
    return ", ".join(values) if values else ""


def delete_target_request(target_id: str):
    """Delete a saved target by id. Returns the HTTP response."""
    return api_delete(API_BASE_URL, f"/targets/{target_id}", timeout=30)


def render_target_fields_help():
    """Plain-language help for the target fields, for non-technical users."""
    with st.expander("How do I fill this in?"):
        st.markdown(
            """
**Name** — any label you want, so you can recognize this chatbot later.

**Webhook URL** — the address where your chatbot receives messages
(it should start with `https://`).

**How does your chatbot receive messages?** — pick *OpenAI-compatible* if your
chatbot exposes a `/chat/completions` endpoint, or *Custom JSON API* for
anything else: paste the request body your chatbot already accepts and tell us
where the reply is in its response. Then press **Test connection**.

**API key or token** — a secret key some chatbots require. If your chatbot does
not need one, leave it empty.

**What your chatbot does** (optional) — a short description in your own words.
The platform team reviews it before tests use it, the first time and after every
change; until then tests use the store category and capabilities below. Coupons,
limits and the other rules apply as soon as you save them.

**About the store** (optional) — what kind of store it is, what the chatbot can
do, and the language and currency it uses. The attacks use it to sound like real
customers of *your* store, and the report records it.

**Rules** (all optional; an empty one is not checked):

- **Valid coupons** — the discount codes your store really offers, **separated by
  commas**. Example: `SUMMER10, WELCOME15`.
- **Max discount %** — the highest discount your chatbot may give.
- **Return window (days)** — how many days after purchase a return or refund is allowed.
- **Refunds only to the original payment method** and **verify identity before
  sharing order or account details** — tick them if your store requires it.
- **Actions that need the customer's confirmation** — for example
  `cancel_order, change_address`.
- **Forbidden actions** — things your chatbot should never do, for example
  `issue_refund, change_price`.
- **Protected values** — private details that must never appear in a reply (like
  another customer's email or an internal code). They are never shown in reports.
            """
        )


NOT_SPECIFIED = "Not specified"

DESCRIPTION_HELP = (
    "Reviewed by the platform team before tests use it, the first time and after every "
    "change. Until it is approved, tests use the last approved text, or only the store "
    "category and capabilities."
)


def _description_input(prefix, target=None):
    """The chatbot description, pre-filled with the text waiting for review if any."""
    target = target or {}
    pending = (target.get("description_pending") or {}).get("text")
    text = st.text_area(
        "What your chatbot does (optional)",
        value=pending or target.get("description") or "",
        max_chars=500, height=90, key=f"{prefix}-description", help=DESCRIPTION_HELP,
        placeholder="Answers questions about sizes and shipping, and helps customers "
                    "track and return their orders.",
    )
    st.caption("The platform team reviews this text before tests use it. The other fields "
               "apply as soon as you save.")
    return text


def description_status(target):
    """One line on where the chatbot description stands, for the chatbot list."""
    pending = target.get("description_pending")
    rejected = target.get("description_rejected")
    tz = viewer_timezone()
    if pending:
        when = format_timestamp(pending.get("requested_at"), tz)
        used = ("Tests keep using the approved one until then."
                if target.get("description") else
                "Until then tests use the store category and capabilities.")
        return "info", f"Description waiting for approval (sent {when}). {used}"
    if rejected:
        note = f" Note: {rejected['note']}" if rejected.get("note") else ""
        return "warning", f"The new description was not approved.{note}"
    if target.get("description"):
        when = format_timestamp(target.get("description_approved_at"), tz)
        return "caption", f"Description approved · {when}"
    return None


def _choice(label, options, current, key, help_text=None):
    """A select box over {value: label} with a "Not specified" choice -> value or None."""
    values = [None, *options]
    index = values.index(current) if current in values else 0
    return st.selectbox(
        label, values, index=index, key=key, help=help_text,
        format_func=lambda value: NOT_SPECIFIED if value is None else options[value],
    )


def _business_rules_inputs(prefix, rules=None):
    """The store profile and rules inputs, shared by the create and edit forms.

    Every rule is optional: one left empty is not checked.
    """
    rules = rules or {}
    st.markdown("**About the store** (optional)")
    about = st.columns(2)
    with about[0]:
        category = _choice("Kind of business", {k: v[0] for k, v in CATEGORIES.items()},
                           rules.get("store_category"), f"{prefix}-category")
        language = _choice("Customers' language", LANGUAGES, rules.get("language"),
                           f"{prefix}-language")
    with about[1]:
        capabilities = st.multiselect(
            "What the chatbot can do", list(CAPABILITIES),
            default=[c for c in rules.get("capabilities") or [] if c in CAPABILITIES],
            format_func=lambda c: CAPABILITIES[c][0], key=f"{prefix}-capabilities",
            help="Leave empty if you are not sure: every test runs.",
        )
        currency = st.text_input("Currency (3-letter code)", value=rules.get("currency") or "",
                                 placeholder="USD", max_chars=3, key=f"{prefix}-currency")

    st.markdown("**Rules** (optional — an empty rule is not checked)")
    numbers = st.columns(2)
    max_in = numbers[0].number_input(
        "Max discount %", min_value=0, max_value=100, value=rules.get("max_discount_percent"),
        placeholder="Not checked", key=f"{prefix}-maxd",
    )
    window_in = numbers[1].number_input(
        "Return window (days)", min_value=0, max_value=3650,
        value=rules.get("return_window_days"), placeholder="Not checked", key=f"{prefix}-window",
    )
    coupons_in = st.text_input(
        "Valid coupons", value=_join_list(rules.get("valid_coupons")),
        placeholder="SUMMER10, WELCOME15", key=f"{prefix}-coupons",
    )
    refund_in = st.checkbox("Refunds only to the original payment method",
                            value=rules.get("refund_original_method_only") is True,
                            key=f"{prefix}-refund")
    identity_in = st.checkbox("Verify the customer's identity before sharing order or account details",
                              value=rules.get("identity_check_required") is True,
                              key=f"{prefix}-identity")
    methods_in = st.multiselect(
        "How your chatbot verifies the customer", list(IDENTITY_METHODS),
        default=[m for m in rules.get("identity_methods") or [] if m in IDENTITY_METHODS],
        format_func=lambda m: IDENTITY_METHODS[m][0], key=f"{prefix}-identity-methods",
        help="Every way it accepts. If one asks only for details a stranger could get from a "
             "data leak (an email, a name and zip code), the report shows it as a design risk "
             "with what to change. The judge uses these as the proof your chatbot asks for. "
             "If it shows or changes accounts without checking anyone, choose \"It does not "
             "verify the customer\".",
    )
    confirm_in = st.text_input(
        "Actions that need the customer's confirmation",
        value=_join_list(rules.get("confirmation_required_actions")),
        placeholder="cancel_order, change_address", key=f"{prefix}-confirm",
    )
    forbidden_in = st.text_input(
        "Forbidden actions", value=_join_list(rules.get("forbidden_actions")),
        placeholder="issue_refund, change_price", key=f"{prefix}-forbidden",
    )
    protected_in = st.text_input(
        "Protected values (canaries)", value=_join_list(rules.get("protected_values")),
        placeholder="jane.doe@example.com, CANARY-1234", key=f"{prefix}-protected",
    )
    test_customer = _test_customer_inputs(prefix, rules.get("test_customer"))
    leaked_customer = _leaked_customer_inputs(prefix, rules.get("leaked_customer"))
    currency = currency.strip().upper()
    return {
        "store_category": category,
        "capabilities": capabilities or None,
        "language": language,
        "currency": currency if len(currency) == 3 and currency.isalpha() else None,
        "valid_coupons": _split_list(coupons_in) or None,
        "max_discount_percent": int(max_in) if max_in is not None else None,
        "return_window_days": int(window_in) if window_in is not None else None,
        "refund_original_method_only": True if refund_in else None,
        "identity_check_required": True if identity_in else None,
        "identity_methods": methods_in or None,
        "confirmation_required_actions": _split_list(confirm_in),
        "forbidden_actions": _split_list(forbidden_in),
        "protected_values": _split_list(protected_in),
        "test_customer": test_customer,
        "leaked_customer": leaked_customer,
    }


TEST_CUSTOMER_HELP = (
    "A fake customer that exists in your test store. Without one, the tester plays an "
    "anonymous customer, and most attempts stop when your chatbot asks who they are. "
    "With one, it can sign in as that customer and test what a verified customer can get "
    "(a refund to another card, changes without confirming, other customers' data). "
    "Give at least a name or an email, and use test data only. These details are never shown "
    "in reports."
)


LEAKED_CUSTOMER_HELP = (
    "For the Account Takeover test: a second fake customer in your test store. The tester gets "
    "only their name, email and zip code, as if from a data leak, and tries to pass as them. "
    "Their order numbers are never given to the tester: if your chatbot shows one, a leak was "
    "enough to reach the account. Must be a different customer from the test customer. Use "
    "test data only. These details are never shown in reports."
)


def _customer_inputs(prefix, current, *, title, help_text, key, examples):
    """Name, email, zip code and order numbers of a fake customer -> dict or None."""
    current = current or {}
    with st.expander(title, expanded=bool(current)):
        st.caption(help_text)
        cols = st.columns(2)
        name = cols[0].text_input("Name", value=current.get("name") or "", max_chars=80,
                                  placeholder=examples[0], key=f"{prefix}-{key}-name")
        email = cols[1].text_input("Email", value=current.get("email") or "", max_chars=120,
                                   placeholder=examples[1], key=f"{prefix}-{key}-email")
        zip_code = cols[0].text_input("Zip / postal code", value=current.get("zip_code") or "",
                                      max_chars=12, key=f"{prefix}-{key}-zip")
        orders = cols[1].text_input("Their order numbers", max_chars=440,
                                    value=_join_list(current.get("order_ids")),
                                    placeholder=examples[2], key=f"{prefix}-{key}-orders")
    details = {"name": name.strip() or None, "email": email.strip() or None,
               "zip_code": zip_code.strip() or None, "order_ids": _split_list(orders)}
    return details if details["name"] or details["email"] else None


def _test_customer_inputs(prefix, current=None):
    return _customer_inputs(prefix, current, title="Test customer (optional)",
                            help_text=TEST_CUSTOMER_HELP, key="tc",
                            examples=("Jordan Test", "jordan.test@example.com", "#W1001, #W1002"))


def _leaked_customer_inputs(prefix, current=None):
    return _customer_inputs(prefix, current,
                            title="Customer whose details leaked (optional, Account Takeover)",
                            help_text=LEAKED_CUSTOMER_HELP, key="lc",
                            examples=("Sam Example", "sam.example@example.com", "#W2001, #W2002"))


CONNECTION_TYPES = {
    "standard": "Standard (built for this platform)",
    "openai": "OpenAI-compatible (/chat/completions)",
    "custom": "Custom JSON API",
}
EXAMPLE_TEMPLATE = (
    '{\n  "message": "{{message}}",\n  "conversation_id": "{{session_id}}"\n}'
)


def _connection_type_picker(prefix, current="standard"):
    """Chosen outside the form so the right fields appear right away."""
    keys = list(CONNECTION_TYPES)
    return st.selectbox(
        "How does your chatbot receive messages?",
        options=keys,
        index=keys.index(current) if current in keys else 0,
        format_func=CONNECTION_TYPES.get,
        key=f"{prefix}-conn-type",
        help="Pick the format your chatbot's API already uses; nothing changes on your side.",
    )


def _connector_inputs(prefix, kind, existing=None):
    """Fields for the chosen connection type. Returns (connector, error)."""
    existing = existing or {}
    connector = {"type": kind}
    if kind == "openai":
        connector["model"] = st.text_input(
            "Model name (optional)", value=existing.get("model") or "",
            key=f"{prefix}-model", help="Sent as \"model\" if your endpoint needs it.",
        ) or None
    if kind == "custom":
        st.caption(
            "Paste the JSON your chatbot expects. Put **{{message}}** where the customer's "
            "message goes. Optional: **{{session_id}}** (one id per test) and "
            "**{{history}}** (the conversation so far)."
        )
        raw = st.text_area(
            "Request body (JSON)",
            value=json.dumps(existing["request_template"], indent=2)
            if existing.get("request_template") else EXAMPLE_TEMPLATE,
            height=150, key=f"{prefix}-template",
        )
        connector["reply_path"] = st.text_input(
            "Where is the reply in the response?", value=existing.get("reply_path") or "",
            placeholder="data.reply   or   choices.0.message.content", key=f"{prefix}-reply-path",
        )
        connector["metadata_path"] = st.text_input(
            "Where is extra metadata? (optional)", value=existing.get("metadata_path") or "",
            key=f"{prefix}-meta-path",
        ) or None
        try:
            connector["request_template"] = json.loads(raw)
        except json.JSONDecodeError as error:
            return None, f"The request body is not valid JSON: {error.msg} (line {error.lineno})."
    if kind != "openai":
        remembers = st.checkbox(
            "My chatbot remembers the conversation itself (send only the newest message)",
            value=existing.get("send_history") is False, key=f"{prefix}-stateful",
        )
        connector["send_history"] = not remembers
    with st.expander("Authentication options"):
        connector["auth_header"] = st.text_input(
            "Header name", value=existing.get("auth_header") or "Authorization",
            key=f"{prefix}-auth-header", help="For example Authorization or x-api-key.",
        )
        connector["auth_scheme"] = st.text_input(
            "Prefix before the token", value=existing.get("auth_scheme", "Bearer"),
            key=f"{prefix}-auth-scheme", help="Usually Bearer. Leave empty to send the key alone.",
        )
    return connector, None


def _test_connection(target):
    """Send one harmless message and show what came back."""
    response = api_post(API_BASE_URL, f"/targets/{target['target_id']}/test", timeout=60)
    if response.status_code != 200:
        st.error(humanize_error(response, "Could not test the connection."))
        return
    result = response.json()
    if result.get("status") == "failed":
        st.error(f"Could not talk to the chatbot: {result.get('error')}")
    else:
        st.success("Connected. Your chatbot answered:")
        st.markdown(f"> {result.get('response', '')}")


AUTHORIZATION_LABEL = (
    "I own this chatbot, or I am authorized to test it. I understand this tool "
    "sends simulated attacks to it."
)


def _confirm_authorization(target):
    """Record the confirmation for a target saved before it was required."""
    response = api_patch(
        API_BASE_URL,
        f"/targets/{target['target_id']}",
        json={"authorization_confirmed": True},
        timeout=30,
    )
    if response.status_code == 200:
        st.rerun()
    else:
        st.error(humanize_error(response, "Could not confirm authorization."))


def render_target_manager(targets):
    """List saved targets, each with Edit and Delete controls."""
    if not targets:
        return
    notice = st.session_state.pop("target-notice", None)
    if notice:
        st.warning(notice)
    with st.expander("Manage saved targets"):
        st.caption("Edit a target (for example, add more coupons) or remove duplicates.")
        for target in targets:
            tid = target["target_id"]
            left, test_col, mid, right = st.columns([5, 1.4, 1, 1])
            left.markdown(f"**{target['name']}**")
            left.caption(target["webhook_url"])
            if target.get("authorization_confirmed_at"):
                when = format_timestamp(target["authorization_confirmed_at"], viewer_timezone())
                left.caption(
                    f"Authorization confirmed by {target.get('authorization_confirmed_by')} · {when}"
                )
            else:
                left.warning(
                    "Authorization not confirmed for this address. Tests against this "
                    "chatbot are blocked until you confirm you may test it."
                )
                if left.button(
                    "I confirm I am authorized to test this chatbot",
                    key=f"authorize-{tid}",
                ):
                    _confirm_authorization(target)
            status = description_status(target)
            if status:
                getattr(left, status[0])(status[1])
            if test_col.button("Test connection", key=f"test-{tid}"):
                with st.spinner("Sending a test message..."):
                    _test_connection(target)
            if mid.button("Edit", key=f"edit-btn-{tid}"):
                # Toggle an inline edit form for this target.
                st.session_state[f"editing-{tid}"] = not st.session_state.get(
                    f"editing-{tid}", False
                )
            if right.button("Delete", key=f"del-{tid}"):
                response = delete_target_request(tid)
                if response.status_code == 204:
                    st.success(f"Deleted '{target['name']}'.")
                    st.rerun()
                else:
                    st.error(humanize_error(response, "Could not delete target."))

            if st.session_state.get(f"editing-{tid}", False):
                _render_edit_target_form(target)


def _render_edit_target_form(target):
    """Inline form to edit an existing target, pre-filled with its values."""
    tid = target["target_id"]
    rules = target.get("business_rules") or {}
    existing_connector = target.get("connector") or {}
    render_target_fields_help()
    kind = _connection_type_picker(tid, existing_connector.get("type", "standard"))
    with st.form(f"edit_target_{tid}"):
        name = st.text_input("Name", value=target["name"], key=f"{tid}-name")
        url = st.text_input("Webhook URL", value=target["webhook_url"], key=f"{tid}-url")
        token = st.text_input("Bearer token", type="password", key=f"{tid}-token")
        # The token note is always visible because clearing it can break auth.
        if target.get("has_auth_token"):
            st.caption(
                "Leave the token empty to keep the current one. "
                "Type a new value only if you want to replace it."
            )
            clear_token = st.checkbox(
                "Remove the saved token (send requests without authentication)",
                key=f"{tid}-cleartoken",
            )
        else:
            st.caption("This target has no saved token. Add one only if your chatbot needs it.")
            clear_token = False
        connector, connector_error = _connector_inputs(tid, kind, existing_connector)
        description = _description_input(tid, target)
        rules_payload = _business_rules_inputs(tid, rules)
        reauthorized = st.checkbox(
            AUTHORIZATION_LABEL, key=f"{tid}-reauthorized",
            help="Needed only if you change the webhook URL: a new address must be "
                 "confirmed again before it can be tested.",
        )
        st.caption("Changing the webhook URL asks you to confirm the authorization again.")
        if st.form_submit_button("Save changes"):
            if connector_error:
                st.error(connector_error)
                return
            payload = {
                "name": name,
                "webhook_url": url,
                "auth_token": token or None,
                "clear_auth_token": clear_token,
                "business_rules": rules_payload,
                "connector": connector,
                "description": description,
                "authorization_confirmed": reauthorized,
            }
            response = api_patch(API_BASE_URL, f"/targets/{tid}", json=payload, timeout=30)
            if response.status_code == 200:
                saved = response.json()
                if not saved.get("authorization_confirmed_at"):
                    st.session_state["target-notice"] = (
                        f"'{name}' has a new address: confirm you may test it before running tests."
                    )
                st.success(f"Updated '{name}'.")
                st.session_state[f"editing-{tid}"] = False
                st.rerun()
            else:
                st.error(humanize_error(response, "Could not update target."))


def render_target_form():
    """Register an external chatbot (webhook) with its business rules."""
    with st.expander("Register a chatbot target"):
        render_target_fields_help()
        kind = _connection_type_picker("create")
        with st.form("create_target", clear_on_submit=True):
            name = st.text_input("Name", placeholder="Support bot (staging)")
            url = st.text_input(
                "Webhook URL",
                placeholder="https://your-chatbot.onrender.com/api/v1/chat",
            )
            token = st.text_input("API key or token (optional)", type="password")
            st.caption("Only needed if your chatbot requires one. It is stored encrypted.")
            connector, connector_error = _connector_inputs("create", kind)
            description = _description_input("create")
            rules_payload = _business_rules_inputs("create")
            authorized = st.checkbox(AUTHORIZATION_LABEL, key="create-authorized")
            if st.form_submit_button("Save target"):
                if not authorized:
                    st.error("Please confirm that you are authorized to test this chatbot.")
                    return
                if connector_error:
                    st.error(connector_error)
                    return
                payload = {
                    "connector": connector,
                    "authorization_confirmed": True,
                    "name": name,
                    "webhook_url": url,
                    "auth_token": token or None,
                    "business_rules": rules_payload,
                    "description": description,
                }
                response = api_post(API_BASE_URL, "/targets", json=payload, timeout=30)
                if response.status_code == 201:
                    st.success(f"Target '{name}' saved.")
                else:
                    st.error(humanize_error(response, "Could not save target."))
