# Add Discount Code Support to Cart

- **Challenge ID:** `cf5a2926-f276-4576-9820-6c19eb0715ed`
- **Difficulty:** `easy`
- **Category:** `backend_development`
- **Language:** `Python`
- **Relevant Modules:** cart
- **Files Likely to Modify:** app/cart/__init__.py, app/cart/service.py

## Problem Statement
Extend app/cart/__init__.py in the 'cart' module of shopping-app to support promotional discount codes around get_cart_summary within the cart boundary.

## Business Context
Customers using shopping-app need promotional percentage discounts applied deterministically during cart calculation without breaking existing totals.

## Functional Requirements
- Support applying percentage-based discount codes within get_cart_summary in app/cart/__init__.py.
- Validate discount code format, active status, and expiration timestamp before applying.
- Reject expired, unknown, or out-of-range (<0% or >100%) discount values with clear errors.
- Ensure subtotal and final total calculations remain accurate and non-negative.

## Non-Functional Requirements
- Preserve existing get_cart_summary signature compatibility for callers that omit a discount code.
- Use integer/decimal-safe rounding to avoid floating-point drift.

## Acceptance Criteria
- Valid active discount codes reduce the calculated total by the configured percentage.
- Expired or malformed discount codes are rejected without mutating stored state.
- All existing pytest tests continue to pass unchanged.

## Expected Behavior
When a valid discount code is supplied to cart, totals reflect the discounted amount; when omitted, behavior matches existing baseline calculations.

## Edge Cases
- Expired discount code at exact boundary timestamp.
- Discount percentage of 0%, 100%, negative values, or >100%.
- Empty cart or zero-amount subtotal.

## Testing Requirements
- Add pytest unit tests covering get_cart_summary in app/cart/__init__.py.
- Verify backwards compatibility with existing tests (tests/test_baseline.py).
- Include negative/edge-case test assertions for invalid and boundary inputs.
