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

- **Intent is the one signal routing can trust.** Out-of-fold accuracy is 95.0% and calibration error 2.8% (target within 5 points). At 0.95, every one of the 306 automatic answers (61.2%, after D-10) had the right intent. Only 4 were errors that routing could have caught.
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
- Out of fold, the models reach 49.0% urgency (majority baseline 45.2%; 48.8% before the impact cues of D-09) and 73.2% answerability (baseline 71.4%, AUC about 0.65).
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

## D-08: Money and data-location commitments escalate, overriding the labels

**Decision:** two keyword rules run with the policy rules, before any confidence check, on the
ticket's subject and body. They are deterministic and the decision log names what matched.

- **`money_commitment`** (billing_query, quota_or_overage): escalate on a refund, dispute,
  chargeback, overcharge, a charge called wrong, a credit, discount or waiver, a contract or price
  change, or cancelling a plan. "Why is my invoice higher" and "explain this charge" still
  auto-answer.
- **`data_location_commitment`** (data_residency): escalate on written confirmation, a contract,
  legal or GDPR requirement, a guarantee, a requirement that data stay in a region, or a request to
  move region. "Which regions do you offer" and "are backups replicated" still auto-answer.

**Why:** the tier-two engineer, in stakeholder discovery: "Billing disputes, because those become
contractual quickly and nothing automated should be making commitments about money. And anything
involving data location, because we get those wrong occasionally even as humans and the
consequence is a compliance problem." The labels never mark either intent `must_not_auto_respond`.
Where his warning and the labels disagree, this rule follows him and overrides the labels.

**Evidence:** keywords were chosen by reading the development tickets only. Validation is
reported, not tuned on. Counts use the labelled intent, so they isolate the rule from classifier
error. "Newly escalated" are tickets the labels say could have been answered: the cost to
first-contact resolution.

| Set | Intent | n | Label escalate | Rule escalates | ...labelled escalate | ...newly escalated (label auto) | All-escalate: newly escalated |
|---|---|---|---|---|---|---|---|
| dev | billing_query | 24 | 3 | 0 | 0 | 0 | 21 |
| dev | quota_or_overage | 23 | 3 | 0 | 0 | 0 | 20 |
| dev | data_residency | 29 | 8 | 24 | 8 | 16 | 21 |
| validation | billing_query | 10 | 1 | 0 | 0 | 0 | 9 |
| validation | quota_or_overage | 2 | 1 | 0 | 0 | 0 | 1 |
| validation | data_residency | 6 | 3 | 5 | 2 | 3 | 3 |

- **Data location:** the written-confirmation and EU-contract tickets are exactly the ones the labels
  sometimes escalate (8 of 24). Identical bodies carry both labels, so the labels cannot be matched
  by anything that reads the text; the rule escalates every copy. A `--no-llm` validation run shows
  `data_location_commitment: 5` in `by_route_rule`.
- **Escalating all data_residency** would add only the 5 development "are backups replicated
  outside our primary region" tickets, all labelled auto, and would have caught the one validation
  ticket the targeted rule misses (VAL-0037, labelled escalate). The targeted rule already escalates
  83% of the intent, so the extra cost is 5 of 500 development tickets. Given "anything involving
  data location", escalating the whole intent is a defensible alternative; set it by adding
  data_residency to `POLICY_ESCALATE`.
- **Money:** no development or validation ticket asks for a refund, credit or contract change, so
  the rule fires on none of them. It guards wording the sets do not contain. The billing tickets the
  labels escalate (3 of 24) share their bodies with auto-labelled copies ("invoice higher",
  "charges for a service I do not believe we use"). Treating "a service we do not use" as a dispute
  was measured and rejected: it escalates 11 development tickets, 9 of them labelled auto, for 2
  labelled escalate (validation: 7 escalated, 6 labelled auto). These ask for an explanation, not a
  commitment, and the grounding guardrail (D-06) stops an answer promising a credit.

**Revisit if:** live tickets contain dispute or refund wording the patterns miss, or the client
asks for all billing or all data-location tickets to go to a person.

## D-09: Urgency sees business-impact cues, and priority favours recall of high

**Decision:** the urgency head reads nine 0/1 business-impact cues next to the embedding
(`URGENCY_CUES` in `src/classify.py`: production, down/outage, cannot/blocked, customers or all
users, urgent/ASAP, revenue/data loss, ship/deploy/release, broken/failing, and a "can wait" cue
such as "how do I" or "no rush"). `priority()` puts a ticket in P1 at P(high) ≥ 0.35 (was 0.40),
and in P3 only when urgency is predicted low *and* P(high) < 0.20.

**Why:** agents work the queue oldest-first and ignore urgency, so priority is the only thing
that moves an urgent ticket forward. The cost is asymmetric. In discovery, Ravi said: "If I am asking how
pagination works, I can wait... If my deployment is failing at nine in the morning and I cannot
ship, four hours is a serious problem." A missed urgent ticket costs more than an over-prioritised one.

**Evidence (development set, out of fold, folds grouped by body):**

| | accuracy | recall high | recall medium | recall low | ECE |
|---|---|---|---|---|---|
| embedding only | 48.8% | 47.9% | 68.6% | 14.8% | 0.043 |
| embedding + impact cues | 49.0% | 51.4% | 64.6% | 18.8% | 0.028 |

- Where the 146 high tickets land: P1 70, P2 64, P3 12 with the cues and the old rule. With the new rule, P1 78, P2 65, P3 3. P1 grows from 23% to 30% of tickets.
- At a 0.30 P1 cut, recall of high in P1 would be 62%, but P1 would hold 42% of the queue and stop meaning much. 0.35 is the middle.
- Tried and rejected: intent as a feature, with out-of-fold intent probabilities or true labels. It lowered accuracy to 45–47% even though the urgency prior per intent is strong (rollback 82% high, security 92% high). The embedding already carries the intent. Customer tier and channel as features also lowered accuracy (43–46%). Class-balanced weights raised recall of high to 56%, but accuracy fell to 42% and recall of medium to 34%.
- Ceiling: identical bodies carry different urgency labels, so a text-only model cannot exceed 73%. Most of the remaining gap is label noise, and it was not chased further.

**Validation (checked only, not tuned):** accuracy 43.8% → 47.5%, recall of high 28% → 28%.
Of the 25 high tickets, P1 holds 8 (was 7) and P3 holds 4 (was 6). Several validation "high"
labels read as routine, for example getting started with a first deployment, or an invoice question.

**Limit:** priority orders the escalation queue and does not change whether a ticket escalates.
High-urgency tickets that are auto-answered are a routing question (`decide()`), not this one.

**Revisit if:** urgency labels are cleaned up, or agents start working the queue by priority and
P1 volume becomes a problem.

## D-10: The non-fluent routing gap is case mix; fix only the retrieval gap behind it

**Finding:** in the validation run, 8 of 19 non-fluent tickets were routed wrongly (57.9% routing
accuracy, against 83.6% for fluent: a 25.7-point gap on the routing decision alone).

**Diagnosis:** each stage was compared by fluency. Development figures are out of fold, grouped by
body.

| Stage (development, out of fold) | Fluent (380) | Non-fluent (120) |
|---|---|---|
| Intent accuracy | 94.5% | 96.7% |
| Mean intent confidence | 0.945 | 0.967 |
| Wrong intent at confidence ≥ 0.95 | 0 | 0 |
| Retrieval hit@3 after the 0.30 floor, distinct tickets | 95.0% | **90.2%** |
| Routing accuracy | 69.2% | 70.0% |
| Wrongly automatic / wrongly escalated | 57 / 60 | 16 / 20 |

- **Classification is not the cause.** Non-fluent intent is as accurate and no more overconfident. On validation, intent was 100% right in both groups. The tier-one agent's "answer the wrong question" does not show up in the classifier.
- **The validation gap is case mix.** All 8 errors were automatic answers to tickets labelled not answerable from the docs, the blind spot recorded in D-04. Routing makes this error on every such ticket regardless of fluency: 9 of 9 fluent, 8 of 8 non-fluent. Those tickets make up 8 of 19 non-fluent validation tickets but 9 of 61 fluent ones (Fisher p = 0.02). In development the mix is even: 27.5% against 28.9% unanswerable (p = 0.82), and so is routing.
- **Within the same kind of ticket, the groups are treated alike.** On validation, labelled-answerable tickets were routed right in 9 of 9 non-fluent and 43 of 44 fluent cases.
- **One real fluency effect, in retrieval.** Before the floor, hit@3 is even (95.1% against 95.0%, D-01). The floor is what removes the right article for short non-fluent tickets such as "same event coming many times", whose best scores sit at 0.19–0.28. Two of them escalated as `no_relevant_docs`, against 1 of 380 fluent tickets.

**Decision:** append the predicted intent to the retrieval query, as in "… wrong setting? (webhook issue)",
when intent confidence is at or above the routing threshold (`retrieval_query` in `src/retrieve.py`).
Below the threshold, the query is left alone so a misread intent cannot pull in the wrong articles.
The change applies to every ticket the same way, and fluency is never an input.

**Result:**

| | Dev fluent | Dev non-fluent | Validation fluent | Validation non-fluent |
|---|---|---|---|---|
| Retrieval hit@3, distinct tickets | 95.0 → 95.0 | **90.2 → 95.1** | 94.9 → 94.9 | 100 → 100 |
| Routing accuracy | 69.2 → 69.2 | 70.0 → 71.7 | 83.6 → 83.6 | 57.9 → 57.9 |
| Wrongly automatic | 57 → 57 | 16 → 16 | 9 → 9 | 8 → 8 |
| Wrongly escalated | 60 → 60 | 20 → 18 | 1 → 1 | 0 → 0 |

- The routing gap (fluent minus non-fluent) went from −0.8 to −2.5 points on development. On validation it stays at +25.7.
- Hit@1 rose in both groups (fluent 86.9 → 88.8, non-fluent 85.4 → 89.0). No unanswerable ticket lost its empty result.
- The chosen thresholds did not move. Intent precision on automatic answers stays 100% ([threshold_selection.md](threshold_selection.md)).

**Rejected:**

- Escalating non-fluent tickets, or raising their threshold. Their intent is no less reliable, so this would deny them automatic answers for an error that equally affects fluent tickets.
- Using the answerability head. On validation it does not separate non-fluent answerable from unanswerable tickets at all (mean 0.72 against 0.72).
- Character n-grams and text normalisation. The classifier is not where non-fluent tickets fail.

**Confidence and caveat:** 19 tickets is a small sample. The 95% interval on 57.9% runs from 33% to
80%, and one ticket is 5.3 points. The case-mix explanation rests on all 8 errors sharing one
mechanism that fluent tickets share too, and on development (120 non-fluent tickets) showing no
routing gap. That makes it a moderately confident conclusion, not a proven one. The validation gap
closes only when the D-04 answerability blind spot is fixed for everyone. The retrieval fix rests
on 4 recovered development tickets and is a small, measured gain.

**Revisit if:** a larger labelled non-fluent sample shows a gap in development-style tickets, or
answerability becomes predictable enough to route on.

## D-11: Answers are sent by default, and held for an agent in review mode

**Decision:** `AUTO_RESPOND_MODE=send` is the default. An answer that passes routing, generation
and every guardrail goes to the customer at once. `AUTO_RESPOND_MODE=review` holds the same
answer as `draft_for_review` instead: nothing is sent, and an agent receives the draft, its cited
pages and the summary in the escalation packet. `REVIEW_TIERS` applies review to named customer
tiers only. The customer-facing disclosure is fixed text for each mode, never model output.

**Why send is the default:** the evaluation gate measures the system answering on its own. Its
first-contact resolution, citation and safety figures are defined over sent replies. Review mode
leaves every routing and guardrail decision unchanged and only stops delivery. So the gate's
figures come from send mode, and review mode adds a human step on top of decisions already
measured.

**Why review mode exists:** about three in four tickets would otherwise be sent with no person
in the loop. The discovery interviews ask for a human step:

- **Sofia (tier one):** a ticket with "a draft and the relevant page attached" would "save me half of every ticket". She does not want to apologise for answers she did not write. A review draft is exactly that packet, and she approves it before it goes out.
- **Ravi (customer):** "here is what I think, here is the page it came from, and a person will confirm" is useful, and he will verify machine-drafted answers first. Both disclosures name the sources. The review disclosure says a person checked the reply, which is true because it is only sent after approval.
- **Marcus (head of support):** would rather it said nothing than something wrong, and enterprise customers will notice worse service. `REVIEW_TIERS=enterprise` gives those accounts human-checked answers while other tiers keep the automatic speed.

**When CloudServe should use review:** in pilot weeks, until agents have seen enough drafts to
trust the guardrails, and for enterprise customers via `REVIEW_TIERS=enterprise`. Return to send
once the share of drafts agents approve unchanged is high enough to justify it. The audit trail
supports that judgement: every outcome record carries `delivery_mode`, `requires_agent_approval`
and `sent_to_customer`.

**Measurement:**

- `first_contact_resolution_pct` counts only replies sent with no person involved, so it falls to 0 in review mode by design.
- `drafted_for_review` is counted apart from sent and escalated tickets.
- `first_contact_resolution_if_drafts_approved_pct` shows the ceiling if agents approve every draft.
- Routing and citation accuracy count drafts as the system's answer, so they read the same in both modes.
- Decision-log reconciliation is unchanged: one outcome record per ticket.

**Limit:** the system records that approval is needed, not that it happened. The approve, edit
and send step lives in the help desk, so the share of drafts approved unchanged is not yet
measured.

**Revisit if:** agents approve nearly every draft unchanged (then switch those tiers back to
send), or the gate starts measuring the human-reviewed flow.
