| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 13 | 0% | 0% | n/a | 54% | 54% | 0/6/0/7 |
| static_checks | 13 | 100% | 86% | 50% | 54% | 100% | 6/0/6/1 |
| execution_checks | 13 | 100% | 0% | 100% | 100% | 100% | 6/0/0/7 |
| full_verifier | 13 | 100% | 0% | 100% | 100% | 100% | 6/0/0/7 |
| ground_truth_oracle | 13 | 100% | 0% | 100% | 100% | 100% | 6/0/0/7 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 100% |
| execution_checks | 100% |
| full_verifier | 100% |
| ground_truth_oracle | 100% |
