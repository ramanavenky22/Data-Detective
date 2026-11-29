# Benchmark Case Format

Each benchmark case is a JSON file. The ground truth must be created and reviewed independently of any LLM output.

Required fields:

- `case_id`: stable unique identifier.
- `question`: natural-language analytical question.
- `error_type`: controlled label such as `wrong_join`, `duplicate_aggregation`, or `incorrect_filter`.
- `correct_sql`: trusted SQL query written by the benchmark author.
- `buggy_sql`: intentionally incorrect SQL query containing the controlled error.
- `expected_detection`: whether the verifier should flag the buggy query.
- `expected_correct_result`: expected result of `correct_sql`.
- `expected_buggy_result`: expected result of `buggy_sql`.
- `evidence_expectations`: evidence that a good verifier should identify.

The schema and CSV files under `data/` are loaded into an in-memory DuckDB database when validating cases. The format may be extended later with fields such as `difficulty`, `question_category`, `null_handling`, or `notes`. Existing required fields should not be renamed after teammates begin implementing against the contract.

## Positive and Negative Cases

Positive cases contain a real, intentionally introduced semantic error and use `expected_detection: true`. Negative cases contain a correct query or a harmless query variation and use `expected_detection: false`. Both are needed to measure detection accuracy and false-positive rate.
