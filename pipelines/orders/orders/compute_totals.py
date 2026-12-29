import argparse
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def compute_totals_by_country(customers: DataFrame, orders: DataFrame) -> DataFrame:
    return (
        orders.join(customers, on="customer_id")
        .groupBy("country")
        .agg(F.sum("amount").alias("total_amount"))
    )


def run(spark: SparkSession, data_dir: Path) -> None:
    customers = spark.read.parquet(str(data_dir / "customers.parquet"))
    orders = spark.read.parquet(str(data_dir / "orders.parquet"))
    totals = compute_totals_by_country(customers, orders)
    totals.write.mode("overwrite").parquet(str(data_dir / "totals_by_country.parquet"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Total order amounts by country.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    spark = SparkSession.builder.master("local[*]").appName("orders").getOrCreate()
    run(spark, args.data_dir)
    spark.stop()
