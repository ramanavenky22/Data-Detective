| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 13 | 0% | 0% | n/a | 46% | 46% | 0/7/0/6 |
| static_checks | 13 | 57% | 0% | 100% | 77% | 67% | 4/3/0/6 |
| execution_checks | 13 | 100% | 0% | 100% | 100% | 100% | 7/0/0/6 |
| full_verifier | 13 | 100% | 0% | 100% | 100% | 100% | 7/0/0/6 |
| ground_truth_oracle | 13 | 100% | 0% | 100% | 100% | 100% | 7/0/0/6 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 57% |
| execution_checks | 100% |
| full_verifier | 100% |
| ground_truth_oracle | 100% |
