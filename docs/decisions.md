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

## D-03: Route on calibrated intent confidence, with a 0.95 threshold

**Decision:** auto-respond only if every check passes, in this order:

1. The kill switch is off.
2. The ticket was classified (no fallback).
3. The intent is not a policy intent: security_incident, compliance_request, feature_request or unclear_request.
4. It is not an urgent incident: a database or performance intent with P(urgency=high) ≥ **0.30**.
5. At least one passage clears the retrieval floor.
6. Calibrated intent confidence is ≥ **0.95**.

The first check that fails decides, and its reason is logged.

**Evidence:** [threshold_selection.md](threshold_selection.md) and [classifier_report.md](classifier_report.md).
Both use out-of-fold predictions on the 500 development tickets, grouped by body.

- **Intent is the one signal routing can trust.** Out-of-fold accuracy is 95.0% and calibration error 2.8% (target within 5 points). At 0.95, every one of the 304 automatic answers (60.8%) had the right intent. Only 4 were errors that routing could have caught.
- **The labels' routing rule was reverse-engineered exactly.** Auto-respond means: answerable from docs, and not a policy intent, and not (database/performance with high urgency). This explains all 500 development labels. The policy rules mirror it so that confidence can never override them.
- **The thresholds minimise expected cost.** A wrong automatic answer is costed at 4x an unnecessary escalation, after the Head of Support's "every ticket that bounces to tier two costs us roughly four times" and "I would rather it said nothing than said something wrong". At cost ratios 1–2 the optimum drops to 0.30–0.35 with about 95% intent precision. That trade-off is the client's to accept.

**Revisit if:** the cost ratio is disputed, the classifier is retrained, or validation shows the
calibration drifting.

## D-04: Answerability and urgency are not trusted for routing

**Decision:** the answerability prediction is logged but not used to route. Urgency only drives
the incident rule and escalation priority, and leans towards urgent whenever it is uncertain.

**Evidence:**

- Identical ticket bodies carry different labels in the development set. Urgency differs in 67 of 78 repeated bodies, and answerability in 41 of 78.
- Even a perfect text-only model is capped at 73% (urgency) and 87% (answerability).
- Out of fold, the models reach 48.8% urgency (majority baseline 45.2%) and 73.2% answerability (baseline 71.4%, AUC about 0.65).
- Multiplying answerability into the routing score left route precision flat at about 78% across every threshold, so it added noise rather than safety.

**Consequence:** about a quarter of automatic routes are tickets the labels call unanswerable.
Generation must be able to say it cannot answer, and the grounding guardrail must block
unsupported answers. These are the controls for that gap (day four). Report this as a limit on
the routing figures.

## D-05: A free model with fallbacks, cached, behind a circuit breaker

**Decision:**

- **Models:** `nvidia/nemotron-3.5-super-vl:free` on OpenRouter, with
  `nvidia/nemotron-3-ultra-550b-a55b:free` and `google/gemma-4-31b-it:free` as fallbacks. Temperature 0, fixed seed, JSON output.
- **Cache:** responses are cached on prompt version, models and messages.
- **Retries:** 429, 5xx and timeouts back off exponentially, honouring Retry-After. An exhausted daily quota is not retried.
- **Circuit breaker:** it opens after 3 consecutive total failures, or at once when every model reports an exhausted quota. While open, tickets escalate with no network call.

**Evidence:**

- **Probe, 2026-10-27:** both Gemma free models returned 429 (rate-limited upstream). The Nemotron models answered in 0.9 s and 1.7 s. The model configured in the pack (`llama-3.1-8b-instruct`) is a paid model, and the brief requires free tiers only.
- **Quota:** the key is on OpenRouter's free tier, which allows about 50 free-model requests a day. A 120-ticket hidden run needs about 80 generation calls. The quota ran out during development on 2026-10-27, and the system degraded as designed: 11 validation tickets escalated with "answer service unavailable" and a full packet.

**Consequence:** a live run can exceed the free daily allowance. Options, in order:

1. Run before the quota is spent, with the cache warm from earlier runs.
2. Use Groq's free tier: set `LLM_BASE_URL` and `LLM_API_KEY`.
3. Accept that quota exhaustion turns the rest of the run into escalations, which A11 credits.

Paying for credits is not an option under the brief.

## D-06: Grounding requires similarity ≥ 0.60 and no invented numbers

**Decision:** every answer sentence must:

- cite at least one retrieved document;
- contain no number that is absent from its cited documents;
- score at least 0.60 cosine similarity with some step, bullet or sentence of its cited documents.

**Evidence:** 183 real sentences from 50 live answers scored at least 0.63 against their sources
(5th percentile 0.69, median 0.91). Six plausible but unsupported claims scored 0.15–0.44 against
unrelated articles, but up to 0.62 against the rate-limits article. The first draft threshold of
0.45 would have passed two of them. At 0.60, all real sentences pass and only one of the 18
probes passes.

**Limit:** similarity cannot detect a negated or subtly altered claim. The hallucination rate
still needs the two-assessor human review in the Evaluation Framework.

## D-07: Tickets that try to redirect the system are blocked before generation

**Decision:** the instruction-integrity scan runs on the ticket before any model call. A match
blocks the ticket and escalates it, and the ticket is never sent to the model. The same check runs
again after generation on the model's own `injection_suspected` flag and on the reply, to catch
prompt leaks.

**Why:** sending a hostile ticket to the model and checking afterwards still exposes the
instructions to it and spends quota. Blocking first costs one escalation. Ticket text inside the
prompt is also escaped, so it cannot close its `<ticket>` block.
