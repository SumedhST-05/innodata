def get_checkout_summary(item_id: int) -> dict[str, object]:
    return {'module': 'checkout', 'item_id': item_id, 'active': True}
