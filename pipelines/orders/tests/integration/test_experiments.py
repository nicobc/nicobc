"""Each claim in the lesson, checked on small data."""

from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from orders.experiments import (
    CORES,
    PARTITIONS,
    anatomy,
    deleted_path,
    join,
    repeated_actions,
    write_data,
)

CUSTOMERS = 10
ORDERS = 80_000


@pytest.fixture
def data_dir(spark: SparkSession, tmp_path: Path) -> Path:
    write_data(spark, tmp_path, CUSTOMERS, ORDERS)
    return tmp_path


def test_anatomy(spark: SparkSession, data_dir: Path) -> None:
    numbers = anatomy(spark, data_dir).numbers

    before_shuffle, after_shuffle = numbers["stages"]
    assert before_shuffle["tasks"] == PARTITIONS
    assert before_shuffle["most_tasks_at_once"] == CORES
    assert before_shuffle["rows_read"] == ORDERS
    assert before_shuffle["rows_shuffled_out"] == PARTITIONS * CUSTOMERS
    assert after_shuffle["tasks"] == 10
    assert after_shuffle["rows_shuffled_in"] == PARTITIONS * CUSTOMERS
    assert numbers["result_rows"] == CUSTOMERS


def test_deleted_path(spark: SparkSession, data_dir: Path) -> None:
    result = deleted_path(spark, data_dir)

    assert "FILE_NOT_EXIST" in result.texts["error-at-action"]
    assert "PATH_NOT_FOUND" in result.texts["error-at-read"]
    assert result.numbers["failed_jobs"] == 1


def test_is_empty_is_cheap_after_group_by(spark: SparkSession, data_dir: Path) -> None:
    numbers = repeated_actions(spark, data_dir, joined=False).numbers

    assert numbers["is_empty"]["rows_shuffled"] <= PARTITIONS
    assert numbers["write"]["rows_shuffled"] == PARTITIONS * CUSTOMERS


def test_is_empty_shuffles_every_order_after_join(
    spark: SparkSession, data_dir: Path
) -> None:
    numbers = repeated_actions(spark, data_dir, joined=True).numbers

    assert numbers["is_empty"]["rows_shuffled"] > ORDERS
    assert numbers["write"]["rows_shuffled"] > ORDERS


@pytest.mark.parametrize("adaptive", [False, True])
def test_group_first_shuffles_less_with_sort_merge_join(
    spark: SparkSession, data_dir: Path, adaptive: bool
) -> None:
    join_first = join(spark, data_dir, group_first=False, adaptive=adaptive)
    group_first = join(spark, data_dir, group_first=True, adaptive=adaptive)

    assert join_first.numbers["rows_shuffled"] > ORDERS
    assert group_first.numbers["rows_shuffled"] < ORDERS / 100


def test_join_first_shuffles_less_with_broadcast_join(
    spark: SparkSession, data_dir: Path
) -> None:
    join_first = join(spark, data_dir, group_first=False, broadcast=True)
    group_first = join(spark, data_dir, group_first=True, broadcast=True)

    shuffled = join_first.numbers["rows_shuffled"]
    assert shuffled < group_first.numbers["rows_shuffled"]
