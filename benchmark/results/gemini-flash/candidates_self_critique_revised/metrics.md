| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 13 | 0% | 0% | n/a | 77% | 77% | 0/3/0/10 |
| static_checks | 13 | 0% | 10% | 0% | 69% | 75% | 0/3/1/9 |
| execution_checks | 13 | 0% | 0% | n/a | 77% | 77% | 0/3/0/10 |
| full_verifier | 13 | 0% | 0% | n/a | 77% | 77% | 0/3/0/10 |
| ground_truth_oracle | 13 | 100% | 0% | 100% | 100% | 100% | 3/0/0/10 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 0% |
| execution_checks | 0% |
| full_verifier | 0% |
| ground_truth_oracle | 100% |
