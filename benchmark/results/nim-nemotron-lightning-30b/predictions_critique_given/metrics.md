| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---:|---:|---:|---|
| execution_success | 83 | 0% | 0% | n/a | 40% | 40% | 0/50/0/33 |
| static_checks | 83 | 52% | 0% | 100% | 71% | 58% | 26/24/0/33 |
| execution_checks | 83 | 38% | 0% | 100% | 63% | 52% | 19/31/0/33 |
| full_verifier | 83 | 82% | 0% | 100% | 89% | 79% | 41/9/0/33 |
| ground_truth_oracle | 83 | 100% | 0% | 100% | 100% | 100% | 50/0/0/33 |
| nim-nemotron-lightning-30b/critique_given | 83 | 94% | 6% | 96% | 94% | 91% | 47/3/2/31 |
| nim-nemotron-lightning-30b/critique_given_tools | 83 | 98% | 3% | 98% | 98% | 97% | 49/1/1/32 |
| nim-nemotron-lightning-30b/critique_given_evidence | 83 | 100% | 6% | 96% | 98% | 100% | 50/0/2/31 |
| nim-nemotron-lightning-30b/critique_given_plain | 83 | 94% | 9% | 94% | 93% | 91% | 47/3/3/30 |

Detection rate by error type:

| Method | aggregation_grain | average_grain | date_boundary | duplicate_aggregation | grouping_mistake | incorrect_aggregation | incorrect_filter | incorrect_sales_channel_filter | incorrect_status_filter | missing_value | temporal_leakage | unit_mismatch | wrong_denominator | wrong_join |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| execution_success | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| static_checks | 0% | 0% | 0% | 0% | 100% | 0% | 62% | 100% | 100% | 100% | 100% | 100% | 33% | 100% |
| execution_checks | 0% | 100% | 100% | 100% | 0% | 0% | 50% | 0% | 0% | 0% | 0% | 0% | 33% | 100% |
| full_verifier | 0% | 100% | 100% | 100% | 100% | 0% | 88% | 100% | 100% | 100% | 100% | 100% | 67% | 100% |
| ground_truth_oracle | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| nim-nemotron-lightning-30b/critique_given | 100% | 100% | 100% | 100% | 100% | 100% | 75% | 100% | 100% | 100% | 50% | 100% | 100% | 100% |
| nim-nemotron-lightning-30b/critique_given_tools | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 50% | 100% | 100% | 100% |
| nim-nemotron-lightning-30b/critique_given_evidence | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| nim-nemotron-lightning-30b/critique_given_plain | 100% | 100% | 100% | 100% | 100% | 100% | 75% | 100% | 100% | 100% | 50% | 100% | 100% | 100% |

By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):

| Method | v1 detection | v1 FPR | v1 TP/FN/FP/TN | v2 detection | v2 FPR | v2 TP/FN/FP/TN | v3 detection | v3 FPR | v3 TP/FN/FP/TN |
|---|---:|---:|---|---:|---:|---|---:|---:|---|
| execution_success | 0% | 0% | 0/12/0/10 | 0% | 0% | 0/20/0/13 | 0% | 0% | 0/18/0/10 |
| static_checks | 67% | 0% | 8/4/0/10 | 70% | 0% | 14/6/0/13 | 22% | 0% | 4/14/0/10 |
| execution_checks | 50% | 0% | 6/6/0/10 | 40% | 0% | 8/12/0/13 | 28% | 0% | 5/13/0/10 |
| full_verifier | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 | 50% | 0% | 9/9/0/10 |
| ground_truth_oracle | 100% | 0% | 12/0/0/10 | 100% | 0% | 20/0/0/13 | 100% | 0% | 18/0/0/10 |
| nim-nemotron-lightning-30b/critique_given | 92% | 0% | 11/1/0/10 | 90% | 15% | 18/2/2/11 | 100% | 0% | 18/0/0/10 |
| nim-nemotron-lightning-30b/critique_given_tools | 100% | 0% | 12/0/0/10 | 95% | 8% | 19/1/1/12 | 100% | 0% | 18/0/0/10 |
| nim-nemotron-lightning-30b/critique_given_evidence | 100% | 0% | 12/0/0/10 | 100% | 15% | 20/0/2/11 | 100% | 0% | 18/0/0/10 |
| nim-nemotron-lightning-30b/critique_given_plain | 92% | 0% | 11/1/0/10 | 90% | 23% | 18/2/3/10 | 100% | 0% | 18/0/0/10 |
