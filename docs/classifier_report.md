# Classifier report

Model `embed-logreg-fafbb0e10c7410b0`, trained on `development_tickets.json` (500 tickets). Figures are out-of-fold over 5 folds grouped by ticket body, so every prediction is on wording the model did not see in training.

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

- Accuracy: 0.488
- Temperature: 1.187
- Expected calibration error (10 bands): 0.0429

| confidence band | n | stated | observed |
|---|---|---|---|
| 0.2-0.4 | 62 | 0.382 | 0.371 |
| 0.4-0.6 | 377 | 0.485 | 0.456 |
| 0.6-0.8 | 61 | 0.645 | 0.803 |

## answerable

- Accuracy: 0.732
- Temperature: 0.932
- Expected calibration error (10 bands): 0.0342

| confidence band | n | stated | observed |
|---|---|---|---|
| 0.4-0.6 | 64 | 0.555 | 0.547 |
| 0.6-0.8 | 328 | 0.717 | 0.75 |
| 0.8-1.0 | 108 | 0.836 | 0.787 |
