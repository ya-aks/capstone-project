# Classifier report

Model `embed-logreg-e3edbb1f28328d1b`, trained on `development_tickets.json` (500 tickets). Figures are out-of-fold over 5 folds grouped by ticket body, so every prediction is on wording the model did not see in training.

## intent

- Accuracy: 0.950
- Temperature: 0.483
- Expected calibration error (10 bands): 0.028

| confidence band | n | stated | observed |
|---|---|---|---|
| 0.2-0.4 | 8 | 0.353 | 0.625 |
| 0.4-0.6 | 12 | 0.53 | 0.75 |
| 0.6-0.8 | 25 | 0.747 | 0.72 |
| 0.8-1.0 | 455 | 0.983 | 0.974 |

## urgency

- Accuracy: 0.490
- Temperature: 1.397
- Expected calibration error (10 bands): 0.0281
- Recall: high 0.514, medium 0.646, low 0.188

| confidence band | n | stated | observed |
|---|---|---|---|
| 0.2-0.4 | 61 | 0.376 | 0.361 |
| 0.4-0.6 | 353 | 0.475 | 0.459 |
| 0.6-0.8 | 85 | 0.652 | 0.706 |
| 0.8-1.0 | 1 | 0.848 | 1.0 |

## answerable

- Accuracy: 0.732
- Temperature: 0.932
- Expected calibration error (10 bands): 0.0342

| confidence band | n | stated | observed |
|---|---|---|---|
| 0.4-0.6 | 64 | 0.555 | 0.547 |
| 0.6-0.8 | 328 | 0.717 | 0.75 |
| 0.8-1.0 | 108 | 0.836 | 0.787 |
