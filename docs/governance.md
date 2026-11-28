# Governance: technical controls

> Written with AI assistance (declared in the report). It covers what the system does, the risk
> ratings and owners, the incident procedure and the declaration. The interpretation of the
> fairness results (section 3) is the author's.

## 1. Decision logging

- **Store:** SQLite at `storage/decisions.db`. The schema is in `src/logging_store.py`.
- **Records:** every stage that decides something writes one record (`ingest` repair, `classification`, `routing`, `generation`, `validation`). Every ticket gets exactly one `outcome` record, including tickets where the pipeline itself failed.
- **Fields:** the record covers the Governance Framework's minimum fields: decision id, timestamp, ticket id, stage, input summary, model name and version, prediction, confidence, alternatives, sources with scores, threshold, action, a plain-language reason, guardrail results, prompt version and requirement ids. It adds a `run_id` and a `details` object for stage-specific evidence.
- **Coverage check:** each harness run reports `decision_log_reconciles` (outcome records = tickets in the file), and a test enforces it. On the 80-ticket validation set it reconciles exactly.
- **Audit trail:** `GET /decisions/{ticket_id}` on the API returns every record behind one outcome.

## 2. Risk register

The mitigation column names the control that exists in the code. Likelihood and impact are rated
Low / Medium / High against the risk matrix in the Project Brief; where a risk has already happened, the
rating says so.

| ID | Risk | Mitigation in the design | Evidence it works | Likelihood | Impact | Owner |
|---|---|---|---|---|---|---|
| R-01 | Confident, incorrect answer | Calibrated intent threshold 0.95 (D-03); model may decline; grounding guardrail (citations retrieved, no invented numbers, similarity ≥ 0.60, D-06) | 0 wrong-intent auto answers out of fold; 0 false blocks on 50 live answers; probe claims blocked | Medium | High | Head of support (Marcus) |
| R-02 | Private data in a reply | Private-data guardrail blocks emails, phones, keys, cards (Luhn), IPs, customer IDs and known customer names; never redact-and-send; independent rescan in metrics | `private_data_in_sent_replies = 0`; tests per pattern | Low | High | System owner (author) |
| R-03 | Customer input treated as instruction | Ticket escaped inside a data block; injection scan **before** any model call (D-07); model flag and output-leak check after | Engineered ticket blocked before generation | Medium | High | System owner (author) |
| R-04 | Some customer groups get worse answers | Fairness segments in every run report (tier, region, fluency, channel, length); policy rules apply equally | See section 3 | Medium | Medium | System owner (author) |
| R-05 | Documentation goes stale | Index rebuilds automatically when `documentation.json` changes; every reply cites its article for the writer to trace | Corpus hash test | Medium | Medium | Technical writer (Ines) |
| R-06 | Model provider unavailable | Backoff, fallback models, circuit breaker, cache; packets built without a model; `--no-llm` drill | Outage tests; 2026-10-27 quota exhaustion degraded to escalations with no errors | High (seen 2026-10-27) | Medium | System owner (author) |
| R-07 | Latency degrades under load | Local classifier and retrieval (p95 under 25 ms without generation); cache; Prometheus latency p50/p95 panel | Validation run metrics | High (p95 7.2 s today) | Medium | System owner (author) |
| R-08 | Costs rise with volume | Free models only; one model call per auto-routed ticket only; cache; quota exhaustion fails safe to escalation | D-05 | Low | Low | Head of support (Marcus) |
| R-09 | Commitments about money or timelines | Commitments guardrail (refunds issued, fixes on our side, dates, roadmap); prompt forbids them | Tests; reference answers pass it with no false positives | Low | High | Tier two lead (Daniel) |
| R-10 | Labels used for tuning are noisy | Routing does not depend on the noisy heads (D-04); limits stated in reports | Classifier report | High (measured) | Medium | System owner (author) |

## 3. Fairness audit

**Method:** every harness run segments its tickets by customer tier, region, language fluency,
channel and length (under or over 25 words, the development median). For each segment it reports:

- auto-answer rate
- routing accuracy against labels
- retrieval hit rate
- citation accuracy

It also reports the widest gap per measure across segments with at least 5 tickets. The results
are in `metrics.json` under `governance.fairness_segments` and `governance.fairness_widest_gaps_pts`.

**Findings so far:** the validation run on 2026-10-27 was distorted by 11 quota escalations. On it:

- Routing accuracy differed by 29.6 points between fluent (77.0%, 61 tickets) and non-fluent (47.4%, 19 tickets).
- Retrieval hit rate differed by 2.3 points across fluency.
- Citation accuracy was 100% in every segment.
- In development data, whole-document retrieval was even across fluency (95.0% against 95.1% hit@3, D-01).

**Fluency audit, 2026-11-10 (D-10).** The routing decisions were re-scored by fluency without the
model: fluent 83.6% (61 tickets), non-fluent 57.9% (19 tickets), a 25.7-point gap. Each stage was
then compared on development data, out of fold:

- **Classification is even.** Intent accuracy is 94.5% fluent against 96.7% non-fluent. Neither group has a confidently wrong intent.
- **Development routing is even:** 69.2% fluent against 70.0% non-fluent.
- **The validation gap is case mix, not different treatment.** All 8 non-fluent errors are automatic answers to tickets labelled unanswerable from the docs. This is the D-04 blind spot, and it catches every such fluent ticket too (9 of 9). Such tickets are 42% of the non-fluent validation sample but 15% of the fluent one (p = 0.02).
- **One fluency effect was real, in retrieval.** The relevance floor removed the right article for short non-fluent tickets: hit@3 was 90.2% against 95.0%.
- **Fix:** add the confidently predicted intent to the retrieval query, for every ticket alike. Non-fluent hit@3 rose to 95.1%, and fluent stayed at 95.0%. Non-fluent development routing rose to 71.7%. Validation figures are unchanged.
- **Not done:** escalating or re-thresholding non-fluent tickets. Their classification is no less reliable, so it would deny them service for an error that is not theirs.

**Caveat:** 19 tickets give a 95% interval of 33–80% on the non-fluent figure. The case-mix
reading is moderately confident, not proven. The remaining gap closes only with a better
answerability signal, which would help both groups.

**[YOU]** Interpret these figures after the live gate run, state the sample sizes, and say whether
the routing gap is the system's or the labels'. Decision D-04 shows the labels are noisy.

## 4. Guardrails

All five run on every generated answer, in production as well as in tests, and any failure blocks.
Results are recorded on pass as well as on fail.

| Guardrail | What it checks | When it fires |
|---|---|---|
| Confidence floor | The routing threshold was actually applied, and a score exists | Block and escalate |
| Instruction integrity | Ticket text before generation; the model's `injection_suspected` flag; prompt leakage in the reply | Block and escalate. If caught before generation, the ticket is never sent to the model |
| Private data | Emails, phone numbers, keys and secrets, card numbers (Luhn), IP addresses, customer IDs, customer names | Block and escalate; never redact and send |
| Grounding | Every sentence cites a retrieved document, states no number absent from its sources, and has similarity ≥ 0.60 to a passage unit | Block and escalate, with the unsupported sentence named |
| Commitments | Refunds issued, credits applied, fixes "on our side", dates, timelines, roadmap, guarantees | Block and escalate |

## 5. Incident response

The steps reference real mechanisms. Containment never waits for approval: anyone on shift may turn the switch on.

| Step | What to do | Who | How long |
|---|---|---|---|
| 1. Detect | Grafana alerts or panels: guardrail blocks spiking, confidence distribution shifting left, pipeline errors above zero, latency p95 over 3 s. Or a complaint naming a reply. | On-shift tier two engineer (Daniel's team) | Minutes |
| 2. Contain | Turn on the kill switch: `touch storage/AUTO_RESPOND_DISABLED`. Every following ticket escalates with its packet. | Whoever detects it: any agent on shift, or the head of support | Under 1 minute |
| 3. Assess | Find the affected tickets with `GET /decisions/{ticket_id}`, or query `storage/decisions.db` by run and `prompt_version`. The record shows the prediction, sources, guardrail results and the reason. | Tier two lead with the system owner | 1 hour |
| 4. Notify | Contact the customers who received the affected replies; brief the Head of Support. | Head of support (Marcus) | Same day |
| 5. Remediate | Fix the article, the prompt (bump its version), the threshold or the guardrail. Rerun the harness on validation and confirm the issue is gone. | System owner; the technical writer (Ines) if an article is wrong | 1–2 days |
| 6. Review | Record what happened and the change in the risk register and PRD revision log. Remove the kill-switch file. | System owner, agreed with the head of support | 1 week |

## 6. Kill switch

| Question | Answer |
|---|---|
| What is the mechanism? | The file `storage/AUTO_RESPOND_DISABLED`, or `AUTO_RESPOND_ENABLED=false` in the environment. Routing reads it on every ticket. |
| Who is authorised to use it? | Turning it on: any tier one or tier two agent on shift, or the head of support, without asking first. Turning it off again: the head of support, after step 5 of the incident procedure. |
| How long until it takes effect? | The next ticket processed. No restart or deploy is needed for the file. |
| What happens to tickets in flight? | A ticket already past routing finishes its path. Every later ticket escalates with a full packet, and Grafana's kill-switch panel shows 1. |
| How is it tested? | `tests/test_route.py::test_kill_switch_file_stops_automatic_answers` and `test_kill_switch_environment_variable`, on every CI run. |

## 7. Declaration

- **This system must never** answer a security incident, an account compromise, a compliance request, a billing dispute or a data-location commitment on its own; send private data; or send a sentence its cited article does not support.
- **The mechanism that enforces that is** the policy and commitment rules in `src/route.py`, which run before any confidence check, and the guardrails in `src/guardrails.py`, which block rather than warn, on every answer, with every decision logged.
- **The most likely way it could still cause harm is** a fluent answer that the similarity check passes but that subtly changes a step (a negated or altered claim), on a ticket the labels call answerable when the documentation only partly covers it.
- **We would not deploy this without first** a two-person review of at least 50 sent answers, a pilot in review mode (`AUTO_RESPOND_MODE=review`) until agents approve most drafts unchanged, and the head of support agreeing the 4-to-1 cost ratio behind the threshold.
