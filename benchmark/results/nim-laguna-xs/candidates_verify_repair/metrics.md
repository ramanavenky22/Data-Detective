| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 84% | 84% | 0/9/0/48 |
| static_checks | 57 | 0% | 0% | n/a | 84% | 84% | 0/9/0/48 |
| execution_checks | 57 | 11% | 0% | 100% | 86% | 86% | 1/8/0/48 |
| full_verifier | 57 | 11% | 0% | 100% | 86% | 86% | 1/8/0/48 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 9/0/0/48 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 0% |
| execution_checks | 11% |
| full_verifier | 11% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/2/0/11 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/5/0/19 |
| static_checks | 0% | 0% | 0/2/0/11 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/5/0/19 |
| execution_checks | 0% | 0% | 0/2/0/11 | 0% | 0% | 0/2/0/18 | 20% | 0% | 1/4/0/19 |
| full_verifier | 0% | 0% | 0/2/0/11 | 0% | 0% | 0/2/0/18 | 20% | 0% | 1/4/0/19 |
| ground_truth_oracle | 100% | 0% | 2/0/0/11 | 100% | 0% | 2/0/0/18 | 100% | 0% | 5/0/0/19 |
