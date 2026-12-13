# Vital-sign urgency model: results on real visits

Source: CDC NHAMCS emergency department public-use files, 2007-2022 (United States).
392,761 visits, of which 252,233 have a recorded triage level (2009-2022).
Train 2009-2019: 221,907. Threshold chosen on 2020: 9,624. Test 2021-2022: 20,702, of which 17.5% were urgent.

| Method | Visits flagged | Urgent visits caught | Flags that were urgent | AUROC | Average precision |
|---|---|---|---|---|---|
| MedOS vital-sign rules | 16.4% | 25.4% | 27.0% | n/a | n/a |
| Logistic regression (used) | 19.9% | 36.9% | 32.4% | 0.675 | 0.326 |
| Gradient boosting (not used) | 19.9% | 38.4% | 33.7% | 0.685 | 0.344 |

## Limits

- Age and vital signs alone are weak evidence for urgency: the complaint matters most.
- United States data from a national sample; it has not been validated for Indian hospitals.
- The labels are nurses' triage ratings, not patient outcomes. Survey weights are not applied.
- It is advisory only and is not clinical validation.
