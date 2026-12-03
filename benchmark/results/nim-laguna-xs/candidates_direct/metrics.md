| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 33% | 0% | 100% | 89% | 89% | 3/6/0/48 |
| static_checks | 57 | 67% | 0% | 100% | 95% | 94% | 6/3/0/48 |
| execution_checks | 57 | 89% | 0% | 100% | 98% | 98% | 8/1/0/48 |
| full_verifier | 57 | 100% | 0% | 100% | 100% | 100% | 9/0/0/48 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 9/0/0/48 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 33% |
| static_checks | 67% |
| execution_checks | 89% |
| full_verifier | 100% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/5/0/15 | 100% | 0% | 3/0/0/21 |
| static_checks | 0% | 0% | 0/1/0/12 | 60% | 0% | 3/2/0/15 | 100% | 0% | 3/0/0/21 |
| execution_checks | 100% | 0% | 1/0/0/12 | 80% | 0% | 4/1/0/15 | 100% | 0% | 3/0/0/21 |
| full_verifier | 100% | 0% | 1/0/0/12 | 100% | 0% | 5/0/0/15 | 100% | 0% | 3/0/0/21 |
| ground_truth_oracle | 100% | 0% | 1/0/0/12 | 100% | 0% | 5/0/0/15 | 100% | 0% | 3/0/0/21 |
