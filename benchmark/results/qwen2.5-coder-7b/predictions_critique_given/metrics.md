| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 22 | 0% | 0% | n/a | 45% | 45% | 0/12/0/10 |
| static_checks | 22 | 67% | 0% | 100% | 82% | 71% | 8/4/0/10 |
| execution_checks | 22 | 50% | 0% | 100% | 73% | 62% | 6/6/0/10 |
| full_verifier | 22 | 100% | 0% | 100% | 100% | 100% | 12/0/0/10 |
| ground_truth_oracle | 22 | 100% | 0% | 100% | 100% | 100% | 12/0/0/10 |
| qwen2.5-coder-7b/critique_given | 22 | 33% | 0% | 100% | 64% | 56% | 4/8/0/10 |
| qwen2.5-coder-7b/critique_given_tools | 1 | 100% | n/a | 100% | 100% | n/a | 1/0/0/0 |
| qwen2.5-coder-7b/critique_given_evidence | 1 | 100% | n/a | 100% | 100% | n/a | 1/0/0/0 |
| qwen2.5-coder-7b/critique_given_plain | 1 | 100% | n/a | 100% | 100% | n/a | 1/0/0/0 |

Detection rate by error type:

| Method | duplicate_aggregation | grouping_mistake | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 100% | 67% | 100% | 100% | 67% | 100% |
| execution_checks | 100% | 0% | 67% | 0% | 0% | 33% | 100% |
| full_verifier | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| qwen2.5-coder-7b/critique_given | 0% | 100% | 33% | 0% | 100% | 0% | 100% |
| qwen2.5-coder-7b/critique_given_tools | n/a | n/a | n/a | n/a | n/a | n/a | 100% |
| qwen2.5-coder-7b/critique_given_evidence | n/a | n/a | n/a | n/a | n/a | n/a | 100% |
| qwen2.5-coder-7b/critique_given_plain | n/a | n/a | n/a | n/a | n/a | n/a | 100% |
