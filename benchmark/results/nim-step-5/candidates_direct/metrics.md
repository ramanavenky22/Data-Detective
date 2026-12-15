| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 96% | 96% | 0/2/0/55 |
| static_checks | 57 | 0% | 13% | 0% | 84% | 96% | 0/2/7/48 |
| execution_checks | 57 | 50% | 0% | 100% | 98% | 98% | 1/1/0/55 |
| full_verifier | 57 | 50% | 0% | 100% | 98% | 98% | 1/1/0/55 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 2/0/0/55 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 0% |
| execution_checks | 50% |
| full_verifier | 50% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | n/a | 0% | 0/0/0/13 | 0% | 0% | 0/1/0/19 | 0% | 0% | 0/1/0/23 |
| static_checks | n/a | 15% | 0/0/2/11 | 0% | 11% | 0/1/2/17 | 0% | 13% | 0/1/3/20 |
| execution_checks | n/a | 0% | 0/0/0/13 | 0% | 0% | 0/1/0/19 | 100% | 0% | 1/0/0/23 |
| full_verifier | n/a | 0% | 0/0/0/13 | 0% | 0% | 0/1/0/19 | 100% | 0% | 1/0/0/23 |
| ground_truth_oracle | n/a | 0% | 0/0/0/13 | 100% | 0% | 1/0/0/19 | 100% | 0% | 1/0/0/23 |
