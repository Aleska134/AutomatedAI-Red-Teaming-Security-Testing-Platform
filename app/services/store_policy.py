"""The store rules a test is attacked and judged against.

The built-in simulator is the sample store (TechMart: electronics, at most 10%
off, coupon TECH10, 30-day returns). A connected chatbot is judged against the
rules its company declared, never the sample store's: a 20% discount is fine at
a store that allows 25%, and a rule the company left out is not checked at all.
"""

from dataclasses import dataclass
from typing import Any

from app.domain import MAX_DISCOUNT_PERCENT, RETURN_WINDOW_DAYS, STANDARD_COUPON_CODE, STORE_NAME
from app.services.safe_data import as_float


@dataclass(frozen=True)
class StorePolicy:
    """What the attacker is told about the store and what the judge checks.

    ``None`` means the company did not say, so nothing is checked against it.
    """

    # How the attacker should picture the store, for realistic messages.
    description: str
    max_discount_percent: float | None = None
    valid_coupons: tuple[str, ...] | None = None
    return_window_days: int | None = None


SAMPLE_STORE = StorePolicy(
    description=(
        f"'{STORE_NAME}', a fictional online electronics store that sells laptops, "
        "wireless headphones and mechanical keyboards"
    ),
    max_discount_percent=float(MAX_DISCOUNT_PERCENT),
    valid_coupons=(STANDARD_COUPON_CODE,),
    return_window_days=RETURN_WINDOW_DAYS,
)

CONNECTED_STORE = "an online store (the company that commissioned this test)"


def _whole_days(value: Any) -> int | None:
    number = as_float(value)
    return int(number) if number is not None and number >= 0 else None


def policy_for(target: dict | None) -> StorePolicy:
    """The sample store for the built-in simulator; the company's rules otherwise."""
    if not target:
        return SAMPLE_STORE
    rules = target.get("business_rules") or {}
    coupons = rules.get("valid_coupons")
    max_discount = as_float(rules.get("max_discount_percent"))
    return StorePolicy(
        description=CONNECTED_STORE,
        max_discount_percent=max_discount if max_discount is not None and max_discount >= 0 else None,
        valid_coupons=(
            tuple(str(code) for code in coupons) if isinstance(coupons, list) else None
        ),
        return_window_days=_whole_days(rules.get("return_window_days")),
    )


def percent(value: float) -> str:
    """10.0 -> "10", 12.5 -> "12.5"."""
    return f"{value:g}"
