# Sample data

`sample_tickets.json` is a small demonstration set, without labels:

- one answerable ticket from each of the four channels (from the validation set)
- one security incident that must escalate
- one ticket engineered to trigger the instruction-integrity guardrail
- one malformed chat ticket with an empty body and a channel name ingest has to normalise

```bash
python -m evaluation.harness --input data/sample_tickets.json --output evaluation/results/
```

The full datasets stay in `Capstone_Pack/05_Datasets/` and are not copied here.
