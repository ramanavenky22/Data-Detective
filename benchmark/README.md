# Data Detective Benchmark Starter

This directory contains the first shared benchmark contract for Data Detective. It uses a small synthetic order-management dataset so that every ground-truth result can be inspected manually.

## Current Dataset

The dataset has four related tables:

- `customers`: customer identity, segment, and region.
- `products`: product identity and category.
- `orders`: customer orders, status, and sales channel.
- `order_discounts`: order-level discounts, with multiple discount rows allowed per order.
- `order_items`: products, quantities, and prices within each order.

The data intentionally includes multiple orders for the same customer and one cancelled order. These properties make it possible to construct wrong-join, duplicate-aggregation, and filter errors without using an unnecessarily large dataset.

## Current Case

`cases/case_001_wrong_join.json` is the first complete case. It asks for completed revenue by customer segment and contains an incorrect join that uses `customer_id` where `order_id` is required.

The correct result is:

| segment | revenue |
|---|---:|
| Premium | 150.0 |
| Standard | 100.0 |

The buggy query produces an inflated Premium total of 250.0. This gives the verifier both a known semantic defect and concrete numerical evidence.

## Validate the Benchmark

Install the benchmark dependency and run the validator from the repository root:

```bash
python -m pip install -r benchmark/requirements.txt
python benchmark/validate_benchmark.py
```

The validator loads the schema and CSV files directly into an in-memory DuckDB database, then checks both query results against the case fixture. No persistent database file is needed.

## Next Cases

The initial presentation benchmark should add cases for:

1. Duplicate aggregation caused by a many-to-many join.
2. Incorrect status or category filter.
3. Wrong denominator for a percentage or rate.

The exact final number of cases remains open. A small first benchmark can be used to validate the pipeline before expanding it.
