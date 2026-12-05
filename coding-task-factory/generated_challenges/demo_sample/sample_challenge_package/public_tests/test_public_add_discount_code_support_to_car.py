from datetime import datetime, timedelta, timezone
import pytest
from app.cart.service import DiscountRule, apply_discount_to_total, validate_discount_rule


# Public tests for: Add Discount Code Support to Cart

def test_public_discount_normal_execution() -> None:
    rule = DiscountRule(code='WELCOME25', percent=25)
    assert apply_discount_to_total(2000, rule) == 1500


def test_public_discount_omitted_preserves_subtotal() -> None:
    assert apply_discount_to_total(1250, None) == 1250


def test_public_discount_rejects_expired_code() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    expired = DiscountRule(code='SPRING', percent=10, expires_at=now - timedelta(hours=1))
    with pytest.raises(ValueError):
        validate_discount_rule(expired, now=now)


def test_public_discount_rejects_invalid_percentage() -> None:
    with pytest.raises(ValueError):
        apply_discount_to_total(1000, DiscountRule(code='BAD', percent=-5))
