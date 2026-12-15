| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 57 | 0% | 0% | n/a | 88% | 88% | 0/7/0/50 |
| static_checks | 57 | 29% | 0% | 100% | 91% | 91% | 2/5/0/50 |
| execution_checks | 57 | 29% | 0% | 100% | 91% | 91% | 2/5/0/50 |
| full_verifier | 57 | 57% | 0% | 100% | 95% | 94% | 4/3/0/50 |
| ground_truth_oracle | 57 | 100% | 0% | 100% | 100% | 100% | 7/0/0/50 |
| nim-nemotron-lightning-30b/self_critique | 57 | 71% | 4% | 71% | 93% | 96% | 5/2/2/48 |

Detection rate by error type:

| Method | candidate_wrong |
|---|---:|
| execution_success | 0% |
| static_checks | 29% |
| execution_checks | 29% |
| full_verifier | 57% |
| ground_truth_oracle | 100% |
| nim-nemotron-lightning-30b/self_critique | 71% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/1/0/12 | 0% | 0% | 0/3/0/17 | 0% | 0% | 0/3/0/21 |
| static_checks | 0% | 0% | 0/1/0/12 | 33% | 0% | 1/2/0/17 | 33% | 0% | 1/2/0/21 |
| execution_checks | 0% | 0% | 0/1/0/12 | 33% | 0% | 1/2/0/17 | 33% | 0% | 1/2/0/21 |
| full_verifier | 0% | 0% | 0/1/0/12 | 67% | 0% | 2/1/0/17 | 67% | 0% | 2/1/0/21 |
| ground_truth_oracle | 100% | 0% | 1/0/0/12 | 100% | 0% | 3/0/0/17 | 100% | 0% | 3/0/0/21 |
| nim-nemotron-lightning-30b/self_critique | 100% | 0% | 1/0/0/12 | 33% | 6% | 1/2/1/16 | 100% | 5% | 3/0/1/20 |
