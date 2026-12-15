| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 91% | 91% | 0/5/0/52 |
| static_checks | 57 | 0% | 0% | n/a | 91% | 91% | 0/5/0/52 |
| execution_checks | 57 | 0% | 0% | n/a | 91% | 91% | 0/5/0/52 |
| full_verifier | 57 | 0% | 0% | n/a | 91% | 91% | 0/5/0/52 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 5/0/0/52 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 0% |
| execution_checks | 0% |
| full_verifier | 0% |
| ground_truth_oracle | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/2/0/22 |
| static_checks | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/2/0/22 |
| execution_checks | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/2/0/22 |
| full_verifier | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/2/0/18 | 0% | 0% | 0/2/0/22 |
| ground_truth_oracle | 100% | 0% | 1/0/0/12 | 100% | 0% | 2/0/0/18 | 100% | 0% | 2/0/0/22 |
