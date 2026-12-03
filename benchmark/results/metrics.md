| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 55 | 0% | 0% | n/a | 42% | 42% | 0/32/0/23 |
| static_checks | 55 | 34% | 0% | 100% | 62% | 52% | 11/21/0/23 |
| execution_checks | 55 | 28% | 0% | 100% | 58% | 50% | 9/23/0/23 |
| full_verifier | 55 | 50% | 0% | 100% | 71% | 59% | 16/16/0/23 |
| ground_truth_oracle | 55 | 100% | 0% | 100% | 100% | 100% | 32/0/0/23 |

Detection rate by error type:

| Method | average_grain | date_boundary | duplicate_aggregation | grouping_mistake | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | missing_value | temporal_leakage | unit_mismatch | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 0% | 0% | 100% | 75% | 100% | 100% | 0% | 0% | 0% | 25% | 100% |
| execution_checks | 0% | 0% | 100% | 0% | 50% | 0% | 0% | 0% | 0% | 0% | 25% | 100% |
| full_verifier | 0% | 0% | 100% | 100% | 75% | 100% | 100% | 0% | 0% | 0% | 50% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/12/0/10 | 0% | 0% | 0/20/0/13 |
| static_checks | 58% | 0% | 7/5/0/10 | 20% | 0% | 4/16/0/13 |
| execution_checks | 33% | 0% | 4/8/0/10 | 25% | 0% | 5/15/0/13 |
| full_verifier | 75% | 0% | 9/3/0/10 | 35% | 0% | 7/13/0/13 |
| ground_truth_oracle | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 |
