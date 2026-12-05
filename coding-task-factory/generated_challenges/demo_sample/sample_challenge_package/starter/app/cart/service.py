def get_cart_summary(item_id: int) -> dict[str, object]:
    return {'module': 'cart', 'item_id': item_id, 'active': True}
