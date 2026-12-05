from datetime import datetime, timezone
import pytest
from app.cart.service import DiscountRule, apply_discount_to_total, validate_discount_rule


def test_hidden_boundary_zero_and_hundred_percent() -> None:
    assert apply_discount_to_total(999, DiscountRule(code='ZERO', percent=0)) == 999
    assert apply_discount_to_total(999, DiscountRule(code='FREE', percent=100)) == 0
    assert apply_discount_to_total(0, DiscountRule(code='HALF', percent=50)) == 0


def test_hidden_boundary_exact_expiration_timestamp() -> None:
    boundary = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    rule = DiscountRule(code='EXACT', percent=15, expires_at=boundary)
    with pytest.raises(ValueError):
        apply_discount_to_total(1000, rule, now=boundary)


def test_hidden_missing_or_whitespace_code_rejected() -> None:
    for bad_code in ('', '   ', '\t'):
        with pytest.raises(ValueError):
            validate_discount_rule(DiscountRule(code=bad_code, percent=10))


def test_hidden_inactive_and_over_hundred_rejected() -> None:
    with pytest.raises(ValueError):
        apply_discount_to_total(1000, DiscountRule(code='OFF', percent=10, active=False))
    with pytest.raises(ValueError):
        apply_discount_to_total(1000, DiscountRule(code='HUGE', percent=101))


def test_hidden_negative_subtotal_rejected() -> None:
    with pytest.raises(ValueError):
        apply_discount_to_total(-1, DiscountRule(code='OK', percent=10))


def test_hidden_integration_consistency_across_calls() -> None:
    rule = DiscountRule(code='SAVE15', percent=15)
    first = apply_discount_to_total(2000, rule)
    second = apply_discount_to_total(2000, rule)
    assert first == second == 1700


from hypothesis import given, settings, strategies as st


@settings(max_examples=25, deadline=None)
@given(
    subtotal=st.integers(min_value=0, max_value=1_000_000),
    p1=st.integers(min_value=0, max_value=100),
    p2=st.integers(min_value=0, max_value=100),
)
def test_hidden_property_discount_invariants(subtotal: int, p1: int, p2: int) -> None:
    r1 = apply_discount_to_total(subtotal, DiscountRule(code='P1', percent=p1))
    r2 = apply_discount_to_total(subtotal, DiscountRule(code='P2', percent=p2))
    assert 0 <= r1 <= subtotal
    assert 0 <= r2 <= subtotal
    if p1 <= p2:
        assert r1 >= r2
