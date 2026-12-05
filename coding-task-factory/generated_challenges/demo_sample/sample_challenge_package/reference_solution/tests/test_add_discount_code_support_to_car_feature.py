from datetime import datetime, timedelta, timezone
import pytest
from app.cart.service import DiscountRule, apply_discount_to_total, validate_discount_rule


def test_valid_discount_reduces_total() -> None:
    rule = DiscountRule(code='SAVE20', percent=20)
    assert apply_discount_to_total(1000, rule) == 800


def test_expired_and_invalid_discounts_rejected() -> None:
    now = datetime.now(timezone.utc)
    expired = DiscountRule(code='OLD', percent=10, expires_at=now - timedelta(minutes=1))
    with pytest.raises(ValueError, match='expired'):
        validate_discount_rule(expired, now=now)
    with pytest.raises(ValueError, match='between 0 and 100'):
        apply_discount_to_total(500, DiscountRule(code='BAD', percent=150))
