"""Run the experiments behind the lesson and write their output and screenshots."""

import argparse
import contextlib
import getpass
import io
import json
import math
import os
import socket
import subprocess
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from playwright.sync_api import Page, sync_playwright
from py4j.protocol import Py4JJavaError
from pyspark.errors import PySparkException
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from orders.compute_totals import compute_totals_by_country
from orders.generate_data import generate_customers, generate_orders

CUSTOMERS = 1_000
ORDERS = 20_000_000
CORES = 4
PARTITIONS = 8
SPLIT_SIZE = "spark.sql.files.maxPartitionBytes"
ADAPTIVE = "spark.sql.adaptive.enabled"
BROADCAST_THRESHOLD = "spark.sql.autoBroadcastJoinThreshold"
SETTINGS = {
    ADAPTIVE: "false",
    BROADCAST_THRESHOLD: "-1",
    "spark.sql.shuffle.partitions": "10",
    # With vectored reads on, the UI misses most of the bytes read from Parquet.
    "spark.hadoop.parquet.hadoop.vectored.io.enabled": "false",
}


@dataclass
class Screenshot:
    name: str
    page: str
    element: str
    expand: str | None = None


@dataclass
class Result:
    texts: dict[str, str]
    numbers: dict[str, Any]
    screenshots: list[Screenshot]


def create_session() -> SparkSession:
    os.environ["SPARK_LOCAL_HOSTNAME"] = "localhost"  # keeps the IP out of the UI
    builder = SparkSession.builder.master(f"local[{CORES}]").appName("spark-lesson")
    return builder.config(map=SETTINGS).getOrCreate()


def write_data(
    spark: SparkSession, data_dir: Path, customer_count: int, order_count: int
) -> None:
    customers = generate_customers(customer_count, seed=42)
    orders = generate_orders(order_count, customer_count, seed=42)
    path = data_dir / "orders.parquet"
    rows_per_partition = math.ceil(order_count / PARTITIONS)
    pq.write_table(customers, data_dir / "customers.parquet")
    pq.write_table(orders, path, row_group_size=rows_per_partition)
    # Spark splits files by size, so this gives one row group per partition.
    spark.conf.set(SPLIT_SIZE, math.ceil(path.stat().st_size / PARTITIONS))


def anatomy(spark: SparkSession, data_dir: Path) -> Result:
    """One groupBy: a job, two stages split by a shuffle, one task per partition."""
    totals = _total_per_customer(_read(spark, data_dir, "orders"))
    result_rows = len(_run(spark, "Total amount per customer", totals.collect))

    query = _find_query(spark, "Total amount per customer")
    (job_id,) = query["successJobIds"]
    stages = _find_stages(spark, query)
    job_page = f"/jobs/job/?id={job_id}"
    return Result(
        texts={"explain": _explain(totals)},
        numbers={
            "stages": [_measure_stage(spark, stage) for stage in stages],
            "result_rows": result_rows,
        },
        screenshots=[
            Screenshot("job", job_page, "#dag-viz-graph svg", "#job-dag-viz"),
            Screenshot("stages", job_page, "#completedStage-table"),
            _screenshot_plan("plan", query),
            Screenshot(
                "tasks",
                f"/stages/stage/?id={stages[0]['stageId']}&attempt=0",
                "#task-assignment-timeline .vis-timeline",
                ".expand-task-assignment-timeline",
            ),
        ],
    )


def deleted_path(spark: SparkSession, data_dir: Path) -> Result:
    """Delete the file: an existing DataFrame fails at the action, a new one at read."""
    totals = _total_per_customer(_read(spark, data_dir, "orders"))
    (data_dir / "orders.parquet").unlink()

    plan = _explain(totals)
    action_error = _catch(
        lambda: _run(spark, "Total amount, file deleted", totals.collect)
    )
    read_error = _catch(lambda: _read(spark, data_dir, "orders"))
    query = _find_query(spark, "Total amount, file deleted")
    return Result(
        texts={
            "explain-after-delete": plan,
            "error-at-action": action_error,
            "error-at-read": read_error,
        },
        numbers={"failed_jobs": len(query["failedJobIds"])},
        screenshots=[Screenshot("failed-query", "/SQL/", "#sql-table")],
    )


def repeated_actions(spark: SparkSession, data_dir: Path, *, joined: bool) -> Result:
    """Check isEmpty, then write: Spark can skip a groupBy to find a row, not a join."""
    orders = _read(spark, data_dir, "orders")
    if joined:
        customers = _read(spark, data_dir, "customers")
        result = compute_totals_by_country(customers, orders)
    else:
        result = _total_per_customer(orders)
    output = str(data_dir / "result.parquet")
    _run(spark, "Is it empty?", result.isEmpty)
    _run(spark, "Write", lambda: result.write.mode("overwrite").parquet(output))

    check, write = _find_query(spark, "Is it empty?"), _find_query(spark, "Write")
    return Result(
        texts={
            "explain": _explain(result),
            "executed-plan-is-empty": check["planDescription"].strip(),
        },
        numbers={
            "is_empty": _measure_query(spark, check),
            "write": _measure_query(spark, write),
        },
        screenshots=[
            Screenshot("queries", "/SQL/", "#sql-table"),
            _screenshot_plan("plan-is-empty", check),
            _screenshot_plan("plan-write", write),
        ],
    )


def join(
    spark: SparkSession,
    data_dir: Path,
    *,
    group_first: bool,
    broadcast: bool = False,
    adaptive: bool = False,
) -> Result:
    """Total by country, adding up per customer before the join or only after it."""
    if broadcast:
        spark.conf.set(BROADCAST_THRESHOLD, "10MB")
    spark.conf.set(ADAPTIVE, adaptive)
    customers = _read(spark, data_dir, "customers")
    orders = _read(spark, data_dir, "orders")
    if group_first:
        orders = orders.groupBy("customer_id").agg(F.sum("amount").alias("amount"))
    totals = compute_totals_by_country(customers, orders)
    _run(spark, "Total amount by country", totals.collect)

    query = _find_query(spark, "Total amount by country")
    return Result(
        texts={"explain": _explain(totals)},
        numbers=_measure_query(spark, query),
        screenshots=[_screenshot_plan("plan", query)],
    )


EXPERIMENTS: dict[str, Callable[[SparkSession, Path], Result]] = {
    "anatomy": anatomy,
    "deleted-path": deleted_path,
    "is-empty-after-group-by": partial(repeated_actions, joined=False),
    "is-empty-after-join": partial(repeated_actions, joined=True),
    "join-first": partial(join, group_first=False),
    "group-first": partial(join, group_first=True),
    "join-first-broadcast": partial(join, group_first=False, broadcast=True),
    "group-first-broadcast": partial(join, group_first=True, broadcast=True),
    "join-first-adaptive": partial(join, group_first=False, adaptive=True),
    "group-first-adaptive": partial(join, group_first=True, adaptive=True),
}


def _read(spark: SparkSession, data_dir: Path, name: str) -> DataFrame:
    path = str(data_dir / f"{name}.parquet")
    return _run(spark, f"Read the schema of {name}", lambda: spark.read.parquet(path))


def _total_per_customer(orders: DataFrame) -> DataFrame:
    return orders.groupBy("customer_id").agg(F.sum("amount").alias("total_amount"))


def _run[T](spark: SparkSession, description: str, action: Callable[[], T]) -> T:
    spark.sparkContext.setJobDescription(description)
    return action()


def _catch(action: Callable[[], object]) -> str:
    try:
        action()
    except (PySparkException, Py4JJavaError) as error:
        message = str(error).split("\n\nJVM stacktrace")[0].split("\n\tat ")[0]
        return f"{type(error).__name__}: {message}".strip()
    raise AssertionError("Expected Spark to raise an error")


def _explain(df: DataFrame) -> str:
    with contextlib.redirect_stdout(io.StringIO()) as output:
        df.explain(extended=True)
    return output.getvalue().strip()


def _get(spark: SparkSession, endpoint: str) -> Any:  # noqa: ANN401
    context = spark.sparkContext
    assert context._jsc is not None
    context._jsc.sc().listenerBus().waitUntilEmpty()  # the UI updates asynchronously
    url = f"{context.uiWebUrl}/api/v1/applications/{context.applicationId}{endpoint}"
    with urllib.request.urlopen(url) as response:
        return json.load(response)


def _find_query(spark: SparkSession, description: str) -> dict[str, Any]:
    queries = _get(spark, "/sql?length=1000")
    return [query for query in queries if query["description"] == description][-1]


def _find_stages(spark: SparkSession, query: dict[str, Any]) -> list[dict[str, Any]]:
    jobs = [_get(spark, f"/jobs/{job_id}") for job_id in query["successJobIds"]]
    stage_ids = {stage_id for job in jobs for stage_id in job["stageIds"]}
    stages = _get(spark, "/stages?status=complete")
    found = [stage for stage in stages if stage["stageId"] in stage_ids]
    return sorted(found, key=lambda stage: stage["stageId"])


def _screenshot_plan(name: str, query: dict[str, Any]) -> Screenshot:
    page = f"/SQL/execution/?id={query['id']}"
    return Screenshot(name, page, "#plan-viz-graph svg > g")


def _measure_query(spark: SparkSession, query: dict[str, Any]) -> dict[str, int]:
    stages = _find_stages(spark, query)
    return {
        "tasks": sum(stage["numTasks"] for stage in stages),
        "rows_read": sum(stage["inputRecords"] for stage in stages),
        "bytes_read": sum(stage["inputBytes"] for stage in stages),
        "rows_shuffled": sum(stage["shuffleWriteRecords"] for stage in stages),
    }


def _measure_stage(spark: SparkSession, stage: dict[str, Any]) -> dict[str, int]:
    tasks = _get(spark, f"/stages/{stage['stageId']}/0")["tasks"].values()
    starts = [_to_millis(task["launchTime"]) for task in tasks]
    # Not `duration`: it ends after the core is freed, so consecutive tasks overlap.
    run_times = [task["taskMetrics"]["executorRunTime"] for task in tasks]
    spans = [(start, start + t) for start, t in zip(starts, run_times, strict=True)]
    return {
        "stage": stage["stageId"],
        "tasks": stage["numTasks"],
        "most_tasks_at_once": max(
            sum(start <= moment < end for start, end in spans) for moment in starts
        ),
        "rows_read": stage["inputRecords"],
        "rows_shuffled_out": stage["shuffleWriteRecords"],
        "rows_shuffled_in": stage["shuffleReadRecords"],
    }


def _to_millis(timestamp: str) -> int:
    parsed = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S.%fGMT")
    return round(parsed.timestamp() * 1000)


def _write(result: Result, spark: SparkSession, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "spark_version": spark.version,
        "settings": {name: spark.conf.get(name) for name in (*SETTINGS, SPLIT_SIZE)},
        "cores": CORES,
        "customers": CUSTOMERS,
        "orders": ORDERS,
        "partitions": PARTITIONS,
        **result.numbers,
    }
    files = {f"{name}.txt": text for name, text in result.texts.items()}
    files["numbers.json"] = json.dumps(report, indent=2)
    for name, text in files.items():
        _check_private(text)
        (output_dir / name).write_text(text + "\n")


def _capture(result: Result, base_url: str, output_dir: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(
            viewport={"width": 1100, "height": 1600}, device_scale_factor=2
        )
        for screenshot in result.screenshots:
            page.goto(base_url + screenshot.page)
            if screenshot.expand:
                page.locator(screenshot.expand).click()
            _crop(page, screenshot, output_dir)
        browser.close()


def _crop(page: Page, screenshot: Screenshot, output_dir: Path) -> None:
    element = page.locator(screenshot.element).first
    element.wait_for()
    # Keep the script name in "collect at /local/path/experiments.py:70", drop the path.
    page.evaluate(
        """() => {
            const walker = document.createTreeWalker(document, 4);
            while (walker.nextNode()) {
                const node = walker.currentNode;
                node.data = node.data.replace(/\\/\\S*\\/(\\w+\\.py)/g, "$1");
            }
        }"""
    )
    page.add_style_tag(content="[class*=scroll], [id*=scroll] { display: none; }")
    page.wait_for_timeout(500)  # the diagrams animate into place
    _check_private(element.text_content() or "")
    element.scroll_into_view_if_needed()
    box = element.bounding_box()
    assert box is not None
    margin = 4
    page.screenshot(
        path=output_dir / f"{screenshot.name}.png",
        clip={
            "x": max(box["x"] - margin, 0),
            "y": max(box["y"] - margin, 0),
            "width": box["width"] + 2 * margin,
            "height": box["height"] + 2 * margin,
        },
    )


def _check_private(text: str) -> None:
    private = (str(Path.home()), getpass.getuser(), socket.gethostname())
    if any(value in text for value in private):
        raise ValueError("The output contains a local username, hostname or path")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", choices=EXPERIMENTS, help="default: all")
    parser.add_argument("--data-dir", type=Path, default=Path("/tmp/spark-lesson"))
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)

    if args.name is None:
        # A new process each, as in a batch job: a stopped session leaves its JVM warm.
        for name in EXPERIMENTS:
            command = [sys.executable, "-m", "orders.experiments", name]
            dirs = ["--data-dir", args.data_dir, "--output-dir", args.output_dir]
            subprocess.run([*command, *dirs], check=True)
        return

    spark = create_session()
    write_data(spark, args.data_dir, CUSTOMERS, ORDERS)
    result = EXPERIMENTS[args.name](spark, args.data_dir)
    _write(result, spark, args.output_dir / args.name)
    _capture(result, spark.sparkContext.uiWebUrl or "", args.output_dir / args.name)
    spark.stop()


if __name__ == "__main__":
    main()
