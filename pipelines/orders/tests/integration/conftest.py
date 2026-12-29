from collections.abc import Iterator

import pytest
from pyspark.sql import SparkSession

from orders.experiments import create_session


@pytest.fixture(scope="session")
def spark_application() -> Iterator[SparkSession]:
    session = create_session()
    yield session
    session.stop()


@pytest.fixture
def spark(spark_application: SparkSession) -> SparkSession:
    """Share one application, but keep settings changed by a test out of the next."""
    return spark_application.newSession()
