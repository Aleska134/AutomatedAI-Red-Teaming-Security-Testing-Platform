"""Per-company onboarded chatbot targets.

A target promotes a transient webhook URL into a saved, reusable record scoped
to one company. Every read is filtered by ``company_id`` so one company can
never see or test another company's targets.

Three things protect what a test is run against:

- The company's own description of its chatbot waits for the admin's approval,
  the first time and after every change. Tests use only the approved text
  (or none). Coupons, limits and the other rules stay freely editable.
- Changing the chatbot's address clears the authorization: the company has to
  confirm again that it may test the new address.
- Every change is written to the target's history (who, what, when), which
  only the admin sees. Secret values (tokens, protected values) are never
  written there, only the fact that they changed.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.auth.encryption import decrypt_secret, encrypt_secret
from app.database import targets_collection
from app.services.description_review import clean_description

# The newest entries kept in a target's history.
HISTORY_LIMIT = 200

# Rule names as the history shows them (values are not written there).
_RULE_NAMES = {
    "store_category": "store category", "capabilities": "what the chatbot can do",
    "language": "customers' language", "currency": "currency",
    "max_discount_percent": "maximum discount", "valid_coupons": "valid coupons",
    "return_window_days": "return window",
    "refund_original_method_only": "refunds only to the original payment method",
    "identity_check_required": "identity check",
    "identity_methods": "how the chatbot verifies customers",
    "confirmation_required_actions": "actions that need confirmation",
    "forbidden_actions": "forbidden actions", "protected_values": "protected values",
    "test_customer": "test customer",
    "leaked_customer": "customer whose details leaked",
}


class TargetError(Exception):
    """Raised when a target operation fails."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _public(target: dict[str, Any]) -> dict[str, Any]:
    """Public view: never expose the stored auth token."""
    return {
        "target_id": target["target_id"],
        "company_id": target["company_id"],
        "name": target["name"],
        "webhook_url": target["webhook_url"],
        "has_auth_token": bool(
            target.get("auth_token_encrypted") or target.get("auth_token")
        ),
        "business_rules": target.get("business_rules"),
        "connector": target.get("connector"),
        "created_at": target["created_at"],
        "authorization_confirmed_at": target.get("authorization_confirmed_at"),
        "authorization_confirmed_by": target.get("authorization_confirmed_by"),
        "description": target.get("description"),
        "description_approved_at": target.get("description_approved_at"),
        "description_pending": _without(target.get("description_pending"), "requested_by"),
        "description_rejected": target.get("description_rejected"),
    }


def _without(record: Optional[dict[str, Any]], key: str) -> Optional[dict[str, Any]]:
    return {k: v for k, v in record.items() if k != key} if record else None


def _entry(by: Optional[str], change: str, detail: str = "") -> dict[str, Any]:
    return {"at": _utc_now(), "by": by, "change": change, "detail": detail}


def _with_history(target: dict[str, Any], *entries: dict[str, Any]) -> list[dict[str, Any]]:
    return [*(target.get("history") or []), *entries][-HISTORY_LIMIT:]


def _rules_changed(old: Optional[dict[str, Any]], new: dict[str, Any]) -> str:
    old = old or {}
    empty = (None, [], "", False)
    changed = [
        _RULE_NAMES.get(key, key) for key in dict.fromkeys([*old, *new])
        if (old.get(key) if old.get(key) not in empty else None)
        != (new.get(key) if new.get(key) not in empty else None)
    ]
    return ", ".join(changed)


def _description_fields(
    target: dict[str, Any], text: Optional[str], by: Optional[str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fields and history for a description the company sent.

    A new text waits for approval; sending the approved text again withdraws a
    pending change; an empty text removes the description at once (less
    context cannot steer a test).
    """
    if text is None:
        return {}, []
    text = clean_description(text)
    pending = target.get("description_pending") or {}
    if not text:
        if not target.get("description") and not pending:
            return {}, []
        return ({"description": None, "description_approved_at": None,
                 "description_approved_by": None, "description_pending": None},
                [_entry(by, "description_removed")])
    if text == target.get("description"):
        if not pending:
            return {}, []
        return {"description_pending": None}, [_entry(by, "description_withdrawn")]
    if text == pending.get("text"):
        return {}, []
    return ({"description_pending": {"text": text, "requested_at": _utc_now(),
                                     "requested_by": by},
             "description_rejected": None},
            [_entry(by, "description_requested", text)])


def create_target(
    *,
    company_id: str,
    name: str,
    webhook_url: str,
    auth_token: Optional[str] = None,
    business_rules: Optional[dict[str, Any]] = None,
    authorized_by: Optional[str] = None,
    connector: Optional[dict[str, Any]] = None,
    description: Optional[str] = None,
) -> dict[str, Any]:
    """Save a target. ``authorized_by`` is who confirmed they may test it.

    A description is saved waiting for the admin's approval.
    """
    target = {
        "target_id": f"target-{uuid.uuid4().hex[:12]}",
        "company_id": company_id,
        "name": name.strip(),
        "webhook_url": webhook_url.strip(),
        # Stored encrypted; the plaintext never touches the database.
        "auth_token_encrypted": encrypt_secret(auth_token) if auth_token else None,
        "business_rules": business_rules,
        "connector": connector,
        "created_at": _utc_now(),
        "authorization_confirmed_at": _utc_now() if authorized_by else None,
        "authorization_confirmed_by": authorized_by,
    }
    fields, entries = _description_fields(target, description, authorized_by)
    target.update(fields)
    target["history"] = [
        _entry(authorized_by, "created", target["webhook_url"]),
        *([_entry(authorized_by, "authorization_confirmed", target["webhook_url"])]
          if authorized_by else []),
        *entries,
    ]
    targets_collection.insert(target)
    return _public(target)


def list_targets(company_id: str) -> list[dict[str, Any]]:
    records = targets_collection.find(company_id=company_id)
    return sorted(
        (_public(t) for t in records),
        key=lambda item: item["created_at"],
        reverse=True,
    )


def get_target(company_id: str, target_id: str) -> Optional[dict[str, Any]]:
    """Return the target (with decrypted auth token) if it belongs to the company."""
    result = targets_collection.find(
        target_id=target_id, company_id=company_id
    )
    if not result:
        return None
    target = dict(result[0])
    encrypted = target.pop("auth_token_encrypted", None)
    if encrypted:
        target["auth_token"] = decrypt_secret(encrypted)
    return target


def update_target(
    company_id: str,
    target_id: str,
    *,
    name: Optional[str] = None,
    webhook_url: Optional[str] = None,
    auth_token: Optional[str] = None,
    clear_auth_token: bool = False,
    business_rules: Optional[dict[str, Any]] = None,
    authorized_by: Optional[str] = None,
    connector: Optional[dict[str, Any]] = None,
    description: Optional[str] = None,
    changed_by: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Update an existing target in place, scoped to the owning company.

    Only the arguments that are provided change; everything else is left as-is.
    Token handling: ``auth_token`` set replaces it; ``clear_auth_token`` removes
    it; otherwise the stored token is kept untouched.
    A new address clears the authorization unless ``authorized_by`` confirms
    it in the same request. ``changed_by`` is who made the change, for the
    history. Returns the public view, or ``None`` if the target does not
    belong to the company (so the caller can return 404).
    """
    existing = targets_collection.find(target_id=target_id, company_id=company_id)
    if not existing:
        return None
    current = existing[0]
    by = changed_by or authorized_by

    fields: dict[str, Any] = {}
    history: list[dict[str, Any]] = []
    if name is not None and name.strip() != current.get("name"):
        fields["name"] = name.strip()
        history.append(_entry(by, "name", f"{current.get('name')} → {fields['name']}"))
    new_url = webhook_url.strip() if webhook_url is not None else None
    address_changed = new_url is not None and new_url != current.get("webhook_url")
    if address_changed:
        fields["webhook_url"] = new_url
        history.append(_entry(by, "webhook_url", f"{current.get('webhook_url')} → {new_url}"))
    if business_rules is not None:
        changed = _rules_changed(current.get("business_rules"), business_rules)
        if changed:
            history.append(_entry(by, "rules", changed))
        fields["business_rules"] = business_rules
    if connector is not None:
        if connector != current.get("connector"):
            history.append(_entry(by, "connector"))
        fields["connector"] = connector
    if clear_auth_token:
        if current.get("auth_token_encrypted"):
            history.append(_entry(by, "auth_token", "removed"))
        fields["auth_token_encrypted"] = None
    elif auth_token:
        fields["auth_token_encrypted"] = encrypt_secret(auth_token)
        history.append(_entry(by, "auth_token", "replaced"))

    description_fields, description_history = _description_fields(current, description, by)
    fields.update(description_fields)
    history.extend(description_history)

    # A confirmation is about one address: a new one must be confirmed again.
    # Otherwise only the first confirmation counts (who authorized and when).
    url = new_url if address_changed else current.get("webhook_url")
    if authorized_by and (address_changed or not current.get("authorization_confirmed_at")):
        fields["authorization_confirmed_at"] = _utc_now()
        fields["authorization_confirmed_by"] = authorized_by
        history.append(_entry(authorized_by, "authorization_confirmed", url))
    elif address_changed and current.get("authorization_confirmed_at"):
        fields["authorization_confirmed_at"] = None
        fields["authorization_confirmed_by"] = None
        history.append(_entry(by, "authorization_cleared", "the address changed"))

    if history:
        fields["history"] = _with_history(current, *history)
    if fields:
        fields["updated_at"] = _utc_now()
        targets_collection.update(
            fields, target_id=target_id, company_id=company_id
        )

    updated = targets_collection.find(target_id=target_id, company_id=company_id)[0]
    return _public(updated)


def list_all_targets() -> list[dict[str, Any]]:
    """Every target with its description review and history (admin only)."""
    targets = []
    for target in targets_collection.all():
        view = _public(target)
        view["description_approved_by"] = target.get("description_approved_by")
        view["description_pending"] = target.get("description_pending")
        view["history"] = list(reversed(target.get("history") or []))
        targets.append(view)
    return sorted(targets, key=lambda item: item["created_at"], reverse=True)


def review_description(
    target_id: str, *, text: str, approve: bool, admin: str, note: Optional[str] = None
) -> Optional[dict[str, Any]]:
    """Approve or reject the description waiting for review.

    ``text`` is the text the admin read: if the company changed it meanwhile,
    nothing happens (``TargetError``) and the admin reviews the new one.
    Returns ``None`` if the target does not exist.
    """
    found = targets_collection.find(target_id=target_id)
    if not found:
        return None
    target = found[0]
    pending = target.get("description_pending") or {}
    if not pending:
        raise TargetError("Nothing is waiting for approval on this chatbot.")
    if pending.get("text") != text:
        raise TargetError("The company changed this description meanwhile; review the new one.")
    now = _utc_now()
    note = clean_description(note) or None
    if approve:
        fields = {"description": pending["text"], "description_approved_at": now,
                  "description_approved_by": admin, "description_pending": None,
                  "description_rejected": None}
        entry = _entry(admin, "description_approved", pending["text"])
    else:
        fields = {"description_pending": None,
                  "description_rejected": {"text": pending["text"], "at": now, "note": note}}
        entry = _entry(admin, "description_rejected", note or "")
    fields["history"] = _with_history(target, entry)
    fields["updated_at"] = now
    targets_collection.update(fields, target_id=target_id, company_id=target["company_id"])
    return _public(targets_collection.find(target_id=target_id)[0])


def delete_target(company_id: str, target_id: str) -> bool:
    if get_target(company_id, target_id) is None:
        return False
    targets_collection.remove(
        target_id=target_id, company_id=company_id
    )
    return True
