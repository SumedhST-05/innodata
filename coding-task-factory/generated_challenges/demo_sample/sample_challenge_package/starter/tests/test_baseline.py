from app.products.service import get_products_summary
from app.cart.service import get_cart_summary
from app.checkout.service import get_checkout_summary
from app.users.service import get_users_summary

def test_products_baseline() -> None:
    assert get_products_summary(1)['active'] is True

def test_cart_baseline() -> None:
    assert get_cart_summary(1)['active'] is True

def test_checkout_baseline() -> None:
    assert get_checkout_summary(1)['active'] is True

def test_users_baseline() -> None:
    assert get_users_summary(1)['active'] is True
