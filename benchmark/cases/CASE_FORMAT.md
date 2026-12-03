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

For negative cases, `buggy_sql` holds the harmless variant (the candidate the verifier judges), `error_type` is `"negative_control"`, `expected_buggy_result` equals `expected_correct_result`, and the optional `variant_of` field names the positive case that asks the same question.

## Optional Fields Used by the Verifier

- `verification_spec`: what the question itself requires, written from the question text only (never from either query). The deterministic verifier (`benchmark/verifier.py`) reads it; it never reads `correct_sql` or expected results.
  - `required_filters`: list of `{"column": ..., "value": ...}` population restrictions stated in the question (e.g. completed orders only). When the question allows several values of one column, use `{"column": ..., "values": [...]}` (e.g. online or partner orders); the query must then leave exactly that set.
  - `expected_group_by`: column names the answer must be grouped by (`[]` = a single overall value).
  - `result_type`: `"rate"` when the answer is a share. Fractional output columns must lie in [0, 1] (0-100 for a column named `pct`/`percent`); if some columns are named as rates (`share`, `rate`, `ratio`, ...), only those are checked.
  - `date_range`: `{"column": ..., "start": "YYYY-MM-DD" or null, "end": ...}`, the inclusive range the question states.
  - `average_over`: `{"key": ...}` when the question asks for an average per entity (e.g. per order: `order_id`).
  - `missing_values`: list of `{"column": ..., "policy": "exclude"}`, NULLs the question says to leave out rather than fill in or count.
  - `output_unit`: the unit a money answer must be in, e.g. `"dollars"` when a column stores cents.
  - `as_of`: `{"date": ..., "columns": [...]}`, time-varying columns that must be read as of the question's date.
- `variant_of`: see above.
- `split`: `"v2"` or `"v3"` (absent = `"v1"`). v1 is the original set, v2 was added later with checks written after seeing it, and v3 is the held-out set written by a teammate without seeing those checks. The evaluator reports metrics per split.
- `answer_columns`: when the trusted result includes helper columns the question does not ask for (e.g. a count next to a percentage), the columns that make up the answer. When grading generated SQL, a result that matches the trusted result restricted to these columns also counts as correct.

Business terms used in questions (revenue, share, percentage) are defined in a comment at the top of `data/schema.sql`, which is shown to the LLM with the schema, so a question has one correct reading.
