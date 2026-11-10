# Routing threshold selection

500 development tickets with out-of-fold predictions grouped by body. The threshold applies to calibrated intent confidence. An automatic answer routing should have caught (wrong intent, policy intent or urgent incident) is costed at 4x an unnecessary escalation. In the labels, 62.2% of tickets should auto-respond.

- **intent precision:** share of automatic answers whose intent was right.
- **route precision:** share the labels say should have been automatic at all.

The gap between the two is tickets whose wording the docs seem to cover but that are labelled unanswerable. Routing cannot see these; generation and the grounding guardrail have to catch them.

## Sweep at incident-urgency threshold 0.3

| auto threshold | auto rate % | intent precision % | route precision % | wrong intent | wrong route | controllable wrong | missed auto | unsafe auto | routing accuracy % | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.05 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.10 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.15 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.20 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.25 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.30 | 71.8 | 94.4 | 77.7 | 20 | 80 | 26 | 32 | 0 | 77.6 | 136 |
| 0.35 | 71.0 | 95.2 | 78.0 | 17 | 78 | 23 | 34 | 0 | 77.6 | 126 |
| 0.40 | 70.6 | 95.2 | 77.9 | 17 | 78 | 23 | 36 | 0 | 77.2 | 128 |
| 0.45 | 70.4 | 95.5 | 77.8 | 16 | 78 | 22 | 37 | 0 | 77.0 | 125 |
| 0.50 | 69.8 | 96.0 | 77.7 | 14 | 78 | 20 | 40 | 0 | 76.4 | 120 |
| 0.55 | 69.8 | 96.0 | 77.7 | 14 | 78 | 20 | 40 | 0 | 76.4 | 120 |
| 0.60 | 68.2 | 95.9 | 77.7 | 14 | 76 | 20 | 46 | 0 | 75.6 | 126 |
| 0.65 | 68.0 | 95.9 | 77.6 | 14 | 76 | 20 | 47 | 0 | 75.4 | 127 |
| 0.70 | 67.8 | 95.9 | 77.6 | 14 | 76 | 20 | 48 | 0 | 75.2 | 128 |
| 0.75 | 66.8 | 95.8 | 77.2 | 14 | 76 | 20 | 53 | 0 | 74.2 | 133 |
| 0.80 | 64.8 | 96.3 | 76.9 | 12 | 75 | 18 | 62 | 0 | 72.6 | 134 |
| 0.85 | 63.2 | 96.5 | 76.3 | 11 | 75 | 17 | 70 | 0 | 71.0 | 138 |
| 0.90 | 61.8 | 97.4 | 76.4 | 8 | 73 | 14 | 75 | 0 | 70.4 | 131 |
| 0.95 **(chosen)** | 57.4 | 100.0 | 75.6 | 0 | 70 | 6 | 94 | 0 | 67.2 | 118 |

## Incident-urgency threshold at the chosen auto threshold

| incident urgency | auto rate % | route precision % | controllable wrong | routing accuracy % |
|---|---|---|---|---|
| 0.3 | 57.4 | 75.6 | 6 | 67.2 |
| 0.4 | 59.8 | 75.3 | 8 | 68.0 |
| 0.5 | 62.8 | 73.9 | 13 | 67.8 |

## Sensitivity to the cost ratio

| wrong-answer cost | auto threshold | incident urgency | auto rate % | intent precision % |
|---|---|---|---|---|
| 1 | 0.35 | 0.5 | 76.8 | 95.6 |
| 2 | 0.55 | 0.4 | 72.4 | 96.1 |
| 4 | 0.95 | 0.3 | 57.4 | 100.0 |
| 9 | 0.95 | 0.3 | 57.4 | 100.0 |
| 19 | 0.95 | 0.3 | 57.4 | 100.0 |

Chosen: `ROUTE_MIN_CONFIDENCE=0.95`, `ROUTE_INCIDENT_URGENCY=0.3`.
