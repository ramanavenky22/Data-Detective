import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "benchmark"))
sys.path.insert(0, str(REPO / "llm_pipeline"))

from db import connect  # noqa: E402

# Shared query fragments over the benchmark data (see benchmark/data/*.csv).
REVENUE = "SUM(oi.quantity * oi.unit_price)"
BY_SEGMENT = ("FROM orders o JOIN customers c ON o.customer_id = c.customer_id "
              "JOIN order_items oi ON oi.order_id = o.order_id")
SEGMENT_SPEC = {"required_filters": [{"column": "status", "value": "completed"}],
                "expected_group_by": ["segment"]}
CHANNEL_SPEC = {"required_filters": [{"column": "status", "value": "completed"}],
                "expected_group_by": ["sales_channel"]}


@pytest.fixture
def connection():
    con = connect()
    yield con
    con.close()


def failed_checks(verdict) -> list[str]:
    return [c.name for c in verdict.checks if c.failed]
