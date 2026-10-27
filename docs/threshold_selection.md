# Routing threshold selection

500 development tickets with out-of-fold predictions grouped by body. The threshold applies to calibrated intent confidence. An automatic answer routing should have caught (wrong intent, policy intent or urgent incident) is costed at 4x an unnecessary escalation. In the labels, 62.2% of tickets should auto-respond.

- **intent precision:** share of automatic answers whose intent was right.
- **route precision:** share the labels say should have been automatic at all.

The gap between the two is tickets whose wording the docs seem to cover but that are labelled unanswerable. Routing cannot see these; generation and the grounding guardrail have to catch them.

## Sweep at incident-urgency threshold 0.3

| auto threshold | auto rate % | intent precision % | route precision % | wrong intent | wrong route | controllable wrong | missed auto | unsafe auto | routing accuracy % | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.05 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.10 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.15 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.20 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.25 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.30 | 74.6 | 95.4 | 78.3 | 17 | 81 | 21 | 19 | 0 | 80.0 | 103 |
| 0.35 | 74.4 | 95.4 | 78.2 | 17 | 81 | 21 | 20 | 0 | 79.8 | 104 |
| 0.40 | 74.0 | 95.4 | 78.1 | 17 | 81 | 21 | 22 | 0 | 79.4 | 106 |
| 0.45 | 73.8 | 95.7 | 78.0 | 16 | 81 | 20 | 23 | 0 | 79.2 | 103 |
| 0.50 | 73.2 | 96.2 | 77.9 | 14 | 81 | 18 | 26 | 0 | 78.6 | 98 |
| 0.55 | 73.2 | 96.2 | 77.9 | 14 | 81 | 18 | 26 | 0 | 78.6 | 98 |
| 0.60 | 71.6 | 96.1 | 77.9 | 14 | 79 | 18 | 32 | 0 | 77.8 | 104 |
| 0.65 | 71.4 | 96.1 | 77.9 | 14 | 79 | 18 | 33 | 0 | 77.6 | 105 |
| 0.70 | 71.2 | 96.1 | 77.8 | 14 | 79 | 18 | 34 | 0 | 77.4 | 106 |
| 0.75 | 70.2 | 96.0 | 77.5 | 14 | 79 | 18 | 39 | 0 | 76.4 | 111 |
| 0.80 | 68.2 | 96.5 | 77.1 | 12 | 78 | 16 | 48 | 0 | 74.8 | 112 |
| 0.85 | 66.6 | 96.7 | 76.6 | 11 | 78 | 15 | 56 | 0 | 73.2 | 116 |
| 0.90 | 65.2 | 97.5 | 76.7 | 8 | 76 | 12 | 61 | 0 | 72.6 | 109 |
| 0.95 **(chosen)** | 60.8 | 100.0 | 76.0 | 0 | 73 | 4 | 80 | 0 | 69.4 | 96 |

## Incident-urgency threshold at the chosen auto threshold

| incident urgency | auto rate % | route precision % | controllable wrong | routing accuracy % |
|---|---|---|---|---|
| 0.3 | 60.8 | 76.0 | 4 | 69.4 |
| 0.4 | 65.8 | 73.6 | 11 | 68.8 |
| 0.5 | 66.8 | 73.7 | 12 | 69.4 |

## Sensitivity to the cost ratio

| wrong-answer cost | auto threshold | incident urgency | auto rate % | intent precision % |
|---|---|---|---|---|
| 1 | 0.35 | 0.5 | 80.8 | 95.8 |
| 2 | 0.30 | 0.3 | 74.6 | 95.4 |
| 4 | 0.95 | 0.3 | 60.8 | 100.0 |
| 9 | 0.95 | 0.3 | 60.8 | 100.0 |
| 19 | 0.95 | 0.3 | 60.8 | 100.0 |

Chosen: `ROUTE_MIN_CONFIDENCE=0.95`, `ROUTE_INCIDENT_URGENCY=0.3`.
