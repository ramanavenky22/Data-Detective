| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 14% | 0% | 100% | 89% | 89% | 1/6/0/50 |
| static_checks | 57 | 43% | 0% | 100% | 93% | 93% | 3/4/0/50 |
| execution_checks | 57 | 14% | 0% | 100% | 89% | 89% | 1/6/0/50 |
| full_verifier | 57 | 43% | 0% | 100% | 93% | 93% | 3/4/0/50 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 7/0/0/50 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 14% |
| static_checks | 43% |
| execution_checks | 14% |
| full_verifier | 43% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 100% | 0% | 1/0/0/12 | 0% | 0% | 0/3/0/17 | 0% | 0% | 0/3/0/21 |
| static_checks | 100% | 0% | 1/0/0/12 | 33% | 0% | 1/2/0/17 | 33% | 0% | 1/2/0/21 |
| execution_checks | 100% | 0% | 1/0/0/12 | 0% | 0% | 0/3/0/17 | 0% | 0% | 0/3/0/21 |
| full_verifier | 100% | 0% | 1/0/0/12 | 33% | 0% | 1/2/0/17 | 33% | 0% | 1/2/0/21 |
| ground_truth_oracle | 100% | 0% | 1/0/0/12 | 100% | 0% | 3/0/0/17 | 100% | 0% | 3/0/0/21 |
