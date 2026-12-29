from decimal import Decimal
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.testing import assertDataFrameEqual

from orders.compute_totals import run


def test_run(spark: SparkSession, tmp_path: Path) -> None:
    customers = spark.createDataFrame(
        [(1, "ES"), (2, "ES"), (3, "FR"), (4, "PT")],
        "customer_id bigint, country string",
    )
    orders = spark.createDataFrame(
        [
            (1, 1, Decimal("10.00")),
            (2, 1, Decimal("0.10")),
            (3, 2, Decimal("0.20")),
            (4, 3, Decimal("5.00")),
        ],
        "order_id bigint, customer_id bigint, amount decimal(10, 2)",
    )
    customers.write.parquet(str(tmp_path / "customers.parquet"))
    orders.write.parquet(str(tmp_path / "orders.parquet"))
    expected_totals = spark.createDataFrame(
        [("ES", Decimal("10.30")), ("FR", Decimal("5.00"))],
        "country string, total_amount decimal(20, 2)",
    )

    run(spark, tmp_path)

    actual_totals = spark.read.parquet(str(tmp_path / "totals_by_country.parquet"))
    assertDataFrameEqual(actual_totals, expected_totals)
