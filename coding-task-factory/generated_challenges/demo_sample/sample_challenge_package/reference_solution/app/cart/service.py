def get_cart_summary(item_id: int) -> dict[str, object]:
    return {'module': 'cart', 'item_id': item_id, 'active': True}

# --- Reference Extension: Discount Code Support ---
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class DiscountRule:
    code: str
    percent: float
    expires_at: datetime | None = None
    active: bool = True


def validate_discount_rule(rule: DiscountRule, *, now: datetime | None = None) -> DiscountRule:
    """Validate discount code active state, percentage bounds, and expiry."""
    if not rule.code or not rule.code.strip():
        raise ValueError('Discount code must not be empty.')
    if not rule.active:
        raise ValueError('Discount code is inactive.')
    if rule.percent < 0 or rule.percent > 100:
        raise ValueError('Discount percentage must be between 0 and 100.')
    current_time = now or datetime.now(timezone.utc)
    if rule.expires_at is not None and current_time >= rule.expires_at:
        raise ValueError('Discount code has expired.')
    return rule


def apply_discount_to_total(
    subtotal_cents: int,
    rule: DiscountRule | None = None,
    *,
    now: datetime | None = None,
) -> int:
    """Apply a validated percentage discount to a non-negative integer subtotal."""
    if subtotal_cents < 0:
        raise ValueError('Subtotal cannot be negative.')
    if rule is None:
        return subtotal_cents
    validated = validate_discount_rule(rule, now=now)
    discount_amount = round(subtotal_cents * (validated.percent / 100.0))
    return max(0, subtotal_cents - discount_amount)
