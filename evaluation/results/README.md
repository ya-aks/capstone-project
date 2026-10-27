# Recorded runs

Each folder is one unattended harness run over a full ticket file. The run's conditions are
listed here, because a figure means little without them.

| Run | Input | Conditions | Processed | Auto-answered | Escalated | Errors | Log reconciles |
|---|---|---|---|---|---|---|---|
| `20261027T152616Z` | `validation_tickets.json` (80) | **Degraded provider.** The OpenRouter free daily quota was exhausted (see D-05). 53 generations came from the response cache, holding real `nemotron-3.5-super-vl:free` answers made earlier the same day. The last 11 tickets the router sent to auto-answer (VAL-0070 onwards) found the provider unavailable and escalated. | 80 | 50 | 30 | 0 | yes |
| `20261027T152627Z` | `validation_tickets.json` (80) | **Outage drill** (`--no-llm`): the model provider was never called. | 80 | 0 | 80 | 0 | yes |

## Still to do

Repeat the validation run with the provider live, after the free quota resets at 00:00 UTC or
with a Groq key, and record it here as the reference run:

```bash
python -m evaluation.harness --input Capstone_Pack/05_Datasets/validation_tickets.json --output evaluation/results/
```

The degraded run understates automation and skews the per-channel fairness figures. Seven of the
11 provider-unavailable escalations were docs comments, because they fell at the end of the file.

The hidden 120-ticket set is run by the assessors. The pack asks the report to state when, and
how many times, any hidden or held-out evaluation was run.

Scratch runs from development are in `scratch/`, which is not committed.
