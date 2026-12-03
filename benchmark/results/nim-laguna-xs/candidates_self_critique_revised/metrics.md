| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 81% | 81% | 0/11/0/46 |
| static_checks | 57 | 36% | 0% | 100% | 88% | 87% | 4/7/0/46 |
| execution_checks | 57 | 36% | 0% | 100% | 88% | 87% | 4/7/0/46 |
| full_verifier | 57 | 73% | 0% | 100% | 95% | 94% | 8/3/0/46 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 11/0/0/46 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 36% |
| execution_checks | 36% |
| full_verifier | 73% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/3/0/10 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/6/0/18 |
| static_checks | 0% | 0% | 0/3/0/10 | 100% | 0% | 2/0/0/18 | 33% | 0% | 2/4/0/18 |
| execution_checks | 67% | 0% | 2/1/0/10 | 0% | 0% | 0/2/0/18 | 33% | 0% | 2/4/0/18 |
| full_verifier | 67% | 0% | 2/1/0/10 | 100% | 0% | 2/0/0/18 | 67% | 0% | 4/2/0/18 |
| ground_truth_oracle | 100% | 0% | 3/0/0/10 | 100% | 0% | 2/0/0/18 | 100% | 0% | 6/0/0/18 |
