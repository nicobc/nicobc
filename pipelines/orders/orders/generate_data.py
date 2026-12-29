import argparse
from decimal import Decimal
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq


def generate_customers(count: int, seed: int) -> pa.Table:
    rng = np.random.default_rng(seed)
    countries = rng.choice(["DE", "ES", "FR", "IT", "PT"], size=count)
    return pa.table(
        {
            "customer_id": np.arange(count),
            "country": pa.array(countries, pa.string()),
        }
    )


def generate_orders(count: int, customer_count: int, seed: int) -> pa.Table:
    """Generate orders of 1.00 to 500.00 placed by customers 0 to customer_count - 1."""
    rng = np.random.default_rng(seed)
    customer_ids = rng.integers(customer_count, size=count)
    cents = pa.array(rng.integers(100, 50_000, size=count, endpoint=True))
    amounts = pc.call_function(
        "multiply", [cents.cast(pa.decimal128(19, 0)), pa.scalar(Decimal("0.01"))]
    )
    return pa.table(
        {
            "order_id": np.arange(count),
            "customer_id": customer_ids,
            "amount": amounts.cast(pa.decimal128(10, 2)),
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Write customers and orders.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--customers", type=int, default=1_000)
    parser.add_argument("--orders", type=int, default=2_000_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    customers = generate_customers(args.customers, args.seed)
    orders = generate_orders(args.orders, args.customers, args.seed)
    args.data_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(customers, args.data_dir / "customers.parquet")
    pq.write_table(orders, args.data_dir / "orders.parquet")
