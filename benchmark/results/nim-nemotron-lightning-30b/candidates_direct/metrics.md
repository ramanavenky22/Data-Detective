| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 86% | 86% | 0/8/0/49 |
| static_checks | 57 | 75% | 0% | 100% | 96% | 96% | 6/2/0/49 |
| execution_checks | 57 | 50% | 0% | 100% | 93% | 92% | 4/4/0/49 |
| full_verifier | 57 | 100% | 0% | 100% | 100% | 100% | 8/0/0/49 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 8/0/0/49 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 75% |
| execution_checks | 50% |
| full_verifier | 100% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/6/0/14 | 0% | 0% | 0/1/0/23 |
| static_checks | 100% | 0% | 1/0/0/12 | 67% | 0% | 4/2/0/14 | 100% | 0% | 1/0/0/23 |
| execution_checks | 100% | 0% | 1/0/0/12 | 50% | 0% | 3/3/0/14 | 0% | 0% | 0/1/0/23 |
| full_verifier | 100% | 0% | 1/0/0/12 | 100% | 0% | 6/0/0/14 | 100% | 0% | 1/0/0/23 |
| ground_truth_oracle | 100% | 0% | 1/0/0/12 | 100% | 0% | 6/0/0/14 | 100% | 0% | 1/0/0/23 |
