| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 13 | 12% | 0% | 100% | 46% | 42% | 1/7/0/5 |
| static_checks | 13 | 62% | 0% | 100% | 77% | 62% | 5/3/0/5 |
| execution_checks | 13 | 88% | 0% | 100% | 92% | 83% | 7/1/0/5 |
| full_verifier | 13 | 100% | 0% | 100% | 100% | 100% | 8/0/0/5 |
| ground_truth_oracle | 13 | 100% | 0% | 100% | 100% | 100% | 8/0/0/5 |
| qwen2.5-coder-7b/self_critique | 13 | 50% | 0% | 100% | 69% | 56% | 4/4/0/5 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 12% |
| static_checks | 62% |
| execution_checks | 88% |
| full_verifier | 100% |
| ground_truth_oracle | 100% |
| qwen2.5-coder-7b/self_critique | 50% |
