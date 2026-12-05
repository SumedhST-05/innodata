import importlib

def test_regression_existing_public_symbols_preserved() -> None:
    mod = importlib.import_module('app.cart.service')
    assert hasattr(mod, 'get_cart_summary')
    assert callable(getattr(mod, 'get_cart_summary'))
