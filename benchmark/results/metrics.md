| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 83 | 0% | 0% | n/a | 40% | 40% | 0/50/0/33 |
| static_checks | 83 | 50% | 0% | 100% | 70% | 57% | 25/25/0/33 |
| execution_checks | 83 | 32% | 0% | 100% | 59% | 49% | 16/34/0/33 |
| full_verifier | 83 | 74% | 0% | 100% | 84% | 72% | 37/13/0/33 |
| ground_truth_oracle | 83 | 100% | 0% | 100% | 100% | 100% | 50/0/0/33 |

Detection rate by error type:

| Method | aggregation_grain | average_grain | date_boundary | duplicate_aggregation | grouping_mistake | incorrect_aggregation | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | missing_value | temporal_leakage | unit_mismatch | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 0% | 0% | 0% | 100% | 0% | 62% | 50% | 100% | 100% | 100% | 100% | 33% | 100% |
| execution_checks | 0% | 100% | 100% | 100% | 0% | 0% | 38% | 0% | 0% | 0% | 0% | 0% | 11% | 100% |
| full_verifier | 0% | 100% | 100% | 100% | 100% | 0% | 75% | 50% | 100% | 100% | 100% | 100% | 44% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/12/0/10 | 0% | 0% | 0/20/0/13 | 0% | 0% | 0/18/0/10 |
| static_checks | 67% | 0% | 8/4/0/10 | 70% | 0% | 14/6/0/13 | 17% | 0% | 3/15/0/10 |
| execution_checks | 50% | 0% | 6/6/0/10 | 40% | 0% | 8/12/0/13 | 11% | 0% | 2/16/0/10 |
| full_verifier | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 | 28% | 0% | 5/13/0/10 |
| ground_truth_oracle | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 | 100% | 0% | 18/0/0/10 |
