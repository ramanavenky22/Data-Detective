| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 79% | 79% | 0/12/0/45 |
| static_checks | 57 | 25% | 0% | 100% | 84% | 83% | 3/9/0/45 |
| execution_checks | 57 | 42% | 0% | 100% | 88% | 87% | 5/7/0/45 |
| full_verifier | 57 | 67% | 0% | 100% | 93% | 92% | 8/4/0/45 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 12/0/0/45 |
| nim-laguna-xs/self_critique | 57 | 25% | 0% | 100% | 84% | 83% | 3/9/0/45 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 25% |
| execution_checks | 42% |
| full_verifier | 67% |
| ground_truth_oracle | 100% |
| nim-laguna-xs/self_critique | 25% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/3/0/10 | 0% | 0% | 0/3/0/17 | 0% | 0% | 0/6/0/18 |
| static_checks | 0% | 0% | 0/3/0/10 | 33% | 0% | 1/2/0/17 | 33% | 0% | 2/4/0/18 |
| execution_checks | 67% | 0% | 2/1/0/10 | 33% | 0% | 1/2/0/17 | 33% | 0% | 2/4/0/18 |
| full_verifier | 67% | 0% | 2/1/0/10 | 67% | 0% | 2/1/0/17 | 67% | 0% | 4/2/0/18 |
| ground_truth_oracle | 100% | 0% | 3/0/0/10 | 100% | 0% | 3/0/0/17 | 100% | 0% | 6/0/0/18 |
| nim-laguna-xs/self_critique | 33% | 0% | 1/2/0/10 | 67% | 0% | 2/1/0/17 | 0% | 0% | 0/6/0/18 |
