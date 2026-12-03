| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 22 | 0% | 0% | n/a | 45% | 45% | 0/12/0/10 |
| static_checks | 22 | 67% | 0% | 100% | 82% | 71% | 8/4/0/10 |
| execution_checks | 22 | 50% | 0% | 100% | 73% | 62% | 6/6/0/10 |
| full_verifier | 22 | 100% | 0% | 100% | 100% | 100% | 12/0/0/10 |
| ground_truth_oracle | 22 | 100% | 0% | 100% | 100% | 100% | 12/0/0/10 |
| gemini-flash/critique_given | 22 | 92% | 0% | 100% | 95% | 91% | 11/1/0/10 |

Detection rate by error type:

| Method | duplicate_aggregation | grouping_mistake | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 100% | 67% | 100% | 100% | 67% | 100% |
| execution_checks | 100% | 0% | 67% | 0% | 0% | 33% | 100% |
| full_verifier | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| gemini-flash/critique_given | 100% | 100% | 67% | 100% | 100% | 100% | 100% |
