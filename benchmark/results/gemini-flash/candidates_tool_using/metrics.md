| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 13 | 0% | 0% | n/a | 92% | 92% | 0/1/0/12 |
| static_checks | 13 | 0% | 8% | 0% | 85% | 92% | 0/1/1/11 |
| execution_checks | 13 | 0% | 0% | n/a | 92% | 92% | 0/1/0/12 |
| full_verifier | 13 | 0% | 0% | n/a | 92% | 92% | 0/1/0/12 |
| ground_truth_oracle | 13 | 100% | 0% | 100% | 100% | 100% | 1/0/0/12 |
| gemini-flash/self_critique | 13 | 0% | 17% | 0% | 77% | 91% | 0/1/2/10 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 0% |
| execution_checks | 0% |
| full_verifier | 0% |
| ground_truth_oracle | 100% |
| gemini-flash/self_critique | 0% |
