| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | n/a | 0% | n/a | 100% | 100% | 0/0/0/57 |
| static_checks | 57 | n/a | 5% | 0% | 95% | 100% | 0/0/3/54 |
| execution_checks | 57 | n/a | 0% | n/a | 100% | 100% | 0/0/0/57 |
| full_verifier | 57 | n/a | 0% | n/a | 100% | 100% | 0/0/0/57 |
| ground_truth_oracle | 57 | n/a | 0% | n/a | 100% | 100% | 0/0/0/57 |
| nim-step-5/self_critique | 57 | n/a | 0% | n/a | 100% | 100% | 0/0/0/57 |

Detection rate by error type:

| Method |  |
|---|
| execution_success |  |
| static_checks |  |
| execution_checks |  |
| full_verifier |  |
| ground_truth_oracle |  |
| nim-step-5/self_critique |  |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | n/a | 0% | 0/0/0/13 | n/a | 0% | 0/0/0/20 | n/a | 0% | 0/0/0/24 |
| static_checks | n/a | 8% | 0/0/1/12 | n/a | 0% | 0/0/0/20 | n/a | 8% | 0/0/2/22 |
| execution_checks | n/a | 0% | 0/0/0/13 | n/a | 0% | 0/0/0/20 | n/a | 0% | 0/0/0/24 |
| full_verifier | n/a | 0% | 0/0/0/13 | n/a | 0% | 0/0/0/20 | n/a | 0% | 0/0/0/24 |
| ground_truth_oracle | n/a | 0% | 0/0/0/13 | n/a | 0% | 0/0/0/20 | n/a | 0% | 0/0/0/24 |
| nim-step-5/self_critique | n/a | 0% | 0/0/0/13 | n/a | 0% | 0/0/0/20 | n/a | 0% | 0/0/0/24 |
