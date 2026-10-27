# Chunking comparison

Input: `Capstone_Pack/05_Datasets/development_tickets.json`, 343 distinct labelled tickets (242 answerable from docs, 101 not). Embedding model all-MiniLM-L6-v2. Hit@k means at least one expected document ranked in the top k; all_expected@5 means every expected document did. AUC measures how well the top retrieval score separates answerable from unanswerable tickets.

| strategy | query | hit@1 | hit@3 | hit@5 | all_expected@5 | mrr | hit@3_fluent | hit@3_non_fluent | answerable_vs_not_auc | latency_ms_p50 |
|---|---|---|---|---|---|---|---|---|---|---|
| document | text | 86.4 | 95.0 | 95.9 | 86.8 | 0.908 | 95.0 | 95.1 | 0.603 | 7.2 |
| document | body | 84.7 | 93.8 | 95.5 | 82.2 | 0.895 | 93.8 | 93.9 | 0.614 | 7.4 |
| section | text | 87.6 | 93.4 | 97.9 | 88.4 | 0.913 | 95.0 | 90.2 | 0.534 | 7.7 |
| section | body | 85.1 | 91.7 | 97.1 | 83.9 | 0.893 | 93.8 | 87.8 | 0.559 | 7.6 |
| recursive_800 | text | 86.4 | 93.8 | 96.7 | 88.0 | 0.905 | 94.4 | 92.7 | 0.595 | 7.7 |
| recursive_800 | body | 84.7 | 90.9 | 95.9 | 83.5 | 0.888 | 90.0 | 92.7 | 0.619 | 7.5 |
| recursive_400 | text | 87.2 | 94.6 | 97.1 | 88.4 | 0.913 | 96.2 | 91.5 | 0.588 | 7.8 |
| recursive_400 | body | 86.0 | 93.4 | 95.5 | 85.5 | 0.895 | 94.4 | 91.5 | 0.606 | 7.6 |

## Relevance threshold for `document` / `text`

| min score | answerable tickets keeping a correct passage % | unanswerable tickets left empty % |
|---|---|---|
| 0.10 | 95.9 | 3.0 |
| 0.15 | 95.9 | 4.0 |
| 0.20 | 95.9 | 6.9 |
| 0.25 | 95.5 | 12.9 |
| 0.30 | 95.0 | 13.9 |
| 0.35 | 93.4 | 16.8 |
| 0.40 | 92.1 | 18.8 |
| 0.45 | 82.6 | 22.8 |
| 0.50 | 72.3 | 35.6 |
| 0.55 | 51.2 | 57.4 |
| 0.60 | 33.9 | 77.2 |
