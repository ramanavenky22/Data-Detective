| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 55 | 0% | 0% | n/a | 42% | 42% | 0/32/0/23 |
| static_checks | 55 | 69% | 0% | 100% | 82% | 70% | 22/10/0/23 |
| execution_checks | 55 | 44% | 0% | 100% | 67% | 56% | 14/18/0/23 |
| full_verifier | 55 | 100% | 0% | 100% | 100% | 100% | 32/0/0/23 |
| ground_truth_oracle | 55 | 100% | 0% | 100% | 100% | 100% | 32/0/0/23 |

Detection rate by error type:

| Method | average_grain | date_boundary | duplicate_aggregation | grouping_mistake | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | missing_value | temporal_leakage | unit_mismatch | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 0% | 0% | 100% | 75% | 100% | 100% | 100% | 100% | 100% | 75% | 100% |
| execution_checks | 100% | 100% | 100% | 0% | 75% | 0% | 0% | 0% | 0% | 0% | 25% | 100% |
| full_verifier | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/12/0/10 | 0% | 0% | 0/20/0/13 |
| static_checks | 67% | 0% | 8/4/0/10 | 70% | 0% | 14/6/0/13 |
| execution_checks | 50% | 0% | 6/6/0/10 | 40% | 0% | 8/12/0/13 |
| full_verifier | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 |
| ground_truth_oracle | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 |
