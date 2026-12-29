from decimal import Decimal

from orders.generate_data import generate_customers, generate_orders


def test_generate_customers() -> None:
    actual_customers = generate_customers(count=100, seed=1)

    assert actual_customers == generate_customers(count=100, seed=1)
    assert actual_customers != generate_customers(count=100, seed=2)
    assert actual_customers["customer_id"].to_pylist() == list(range(100))


def test_generate_orders() -> None:
    actual_orders = generate_orders(count=1_000, customer_count=10, seed=1)

    assert actual_orders == generate_orders(count=1_000, customer_count=10, seed=1)
    assert actual_orders != generate_orders(count=1_000, customer_count=10, seed=2)
    assert actual_orders["order_id"].to_pylist() == list(range(1_000))
    assert set(actual_orders["customer_id"].to_pylist()) == set(range(10))
    assert min(actual_orders["amount"].to_pylist()) >= Decimal("1.00")
    assert max(actual_orders["amount"].to_pylist()) <= Decimal("500.00")
