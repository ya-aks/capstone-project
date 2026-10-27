# Design decisions

One entry per decision that a reviewer could reasonably ask "why?" about. Each records the
evidence and what would make us revisit it.

> Draft rationale written with AI assistance from the measured results. Review it, and rewrite
> it in your own words where it feeds the report.

## D-01: Chunk the corpus one passage per article

**Decision:** `CHUNKING_STRATEGY=document`. Each of the 29 articles is one passage, and the query
is the ticket's subject plus body.

**Evidence:** [chunking_comparison.md](chunking_comparison.md), 343 distinct development tickets,
242 of them answerable from the docs.

- Four strategies were tried: whole document, section, and the Setup Guide splitter at 800 and 400 characters. All landed within 91–95% hit@3. A 1–2 point gap is 3–5 tickets, which is within noise at this sample size.
- Section chunking had the best hit@1 and hit@5. But its hit@3 on non-fluent tickets fell to 90.2%, against 95.0% fluent, close to the 5-point fairness limit.
- Whole-document chunking was the most even across fluency (95.0 vs 95.1) and the best at hit@3.
- Articles are short (median 177 words, max 214), so a whole article fits easily into the generation prompt. Citing at article level is also what the technical writer asked for: she needs to know which article an answer came from.
- Subject plus body beat body alone for every strategy, by 1–4 points on hit@3, despite some subjects not matching their bodies.

**Revisit if:** articles grow past roughly 500 words, or the corpus grows enough that whole-article
passages start pulling in irrelevant text.

## D-02: Relevance floor of 0.30 cosine similarity

**Decision:** `RETRIEVAL_MIN_SCORE=0.30`. Passages scoring below it are dropped. If nothing
remains, retrieval returns an empty list.

**Evidence:** threshold table in [chunking_comparison.md](chunking_comparison.md).

| Threshold | Answerable tickets keeping a correct passage | Unanswerable tickets left with no passage |
|---|---|---|
| 0.10 | 95.9% | 3.0% |
| **0.30** | **95.0%** | **13.9%** |
| 0.40 | 92.1% | 18.8% |
| 0.50 | 72.3% | 35.6% |

- At 0.30 the floor costs 0.9 points of recall and empties the result for 14% of unanswerable tickets.
- Above 0.40, recall falls steeply.

**Consequence for the design:** the top retrieval score separates answerable from unanswerable
tickets only weakly (AUC 0.60). Retrieval therefore cannot be what decides whether to answer.
That decision rests on intent classification and the policy rules in routing. The retrieval floor
only removes clearly irrelevant passages.

**Revisit if:** the embedding model or chunking strategy changes. Rerun
`python -m evaluation.chunking_comparison`.
