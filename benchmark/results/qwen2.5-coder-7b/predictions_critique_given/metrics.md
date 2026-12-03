| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 83 | 0% | 0% | n/a | 40% | 40% | 0/50/0/33 |
| static_checks | 83 | 52% | 0% | 100% | 71% | 58% | 26/24/0/33 |
| execution_checks | 83 | 38% | 0% | 100% | 63% | 52% | 19/31/0/33 |
| full_verifier | 83 | 82% | 0% | 100% | 89% | 79% | 41/9/0/33 |
| ground_truth_oracle | 83 | 100% | 0% | 100% | 100% | 100% | 50/0/0/33 |
| qwen2.5-coder-7b/critique_given | 22 | 33% | 0% | 100% | 64% | 56% | 4/8/0/10 |
| qwen2.5-coder-7b/critique_given_tools | 1 | 100% | n/a | 100% | 100% | n/a | 1/0/0/0 |
| qwen2.5-coder-7b/critique_given_evidence | 1 | 100% | n/a | 100% | 100% | n/a | 1/0/0/0 |
| qwen2.5-coder-7b/critique_given_plain | 1 | 100% | n/a | 100% | 100% | n/a | 1/0/0/0 |

Detection rate by error type:

| Method | aggregation_grain | average_grain | date_boundary | duplicate_aggregation | grouping_mistake | incorrect_aggregation | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | missing_value | temporal_leakage | unit_mismatch | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 0% | 0% | 0% | 100% | 0% | 62% | 100% | 100% | 100% | 100% | 100% | 33% | 100% |
| execution_checks | 0% | 100% | 100% | 100% | 0% | 0% | 50% | 0% | 0% | 0% | 0% | 0% | 33% | 100% |
| full_verifier | 0% | 100% | 100% | 100% | 100% | 0% | 88% | 100% | 100% | 100% | 100% | 100% | 67% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| qwen2.5-coder-7b/critique_given | n/a | n/a | n/a | 0% | 100% | n/a | 33% | 0% | 100% | n/a | n/a | n/a | 0% | 100% |
| qwen2.5-coder-7b/critique_given_tools | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 100% |
| qwen2.5-coder-7b/critique_given_evidence | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 100% |
| qwen2.5-coder-7b/critique_given_plain | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/12/0/10 | 0% | 0% | 0/20/0/13 | 0% | 0% | 0/18/0/10 |
| static_checks | 67% | 0% | 8/4/0/10 | 70% | 0% | 14/6/0/13 | 22% | 0% | 4/14/0/10 |
| execution_checks | 50% | 0% | 6/6/0/10 | 40% | 0% | 8/12/0/13 | 28% | 0% | 5/13/0/10 |
| full_verifier | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 | 50% | 0% | 9/9/0/10 |
| ground_truth_oracle | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 | 100% | 0% | 18/0/0/10 |
| qwen2.5-coder-7b/critique_given | 33% | 0% | 4/8/0/10 | n/a | n/a | n/a | n/a | n/a | n/a |
| qwen2.5-coder-7b/critique_given_tools | 100% | n/a | 1/0/0/0 | n/a | n/a | n/a | n/a | n/a | n/a |
| qwen2.5-coder-7b/critique_given_evidence | 100% | n/a | 1/0/0/0 | n/a | n/a | n/a | n/a | n/a | n/a |
| qwen2.5-coder-7b/critique_given_plain | 100% | n/a | 1/0/0/0 | n/a | n/a | n/a | n/a | n/a | n/a |
