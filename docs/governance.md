# Governance: technical controls

> **Status: draft for you to review.** This file was written with AI assistance and covers the
> parts of the Governance Framework that describe what the system *does*: schema, controls,
> mechanisms and measured results. The parts that are your judgement are marked **[YOU]**:
> likelihood and impact ratings, owners, the interpretation of the fairness results, and the
> final declaration. Complete those in `Capstone_Pack/03_Reference/Governance_Framework.docx`,
> and declare the AI assistance in your report.

## 1. Decision logging

- **Store:** SQLite at `storage/decisions.db`. The schema is in `src/logging_store.py`.
- **Records:** every stage that decides something writes one record (`ingest` repair, `classification`, `routing`, `generation`, `validation`). Every ticket gets exactly one `outcome` record, including tickets where the pipeline itself failed.
- **Fields:** the record covers the Governance Framework's minimum fields: decision id, timestamp, ticket id, stage, input summary, model name and version, prediction, confidence, alternatives, sources with scores, threshold, action, a plain-language reason, guardrail results, prompt version and requirement ids. It adds a `run_id` and a `details` object for stage-specific evidence.
- **Coverage check:** each harness run reports `decision_log_reconciles` (outcome records = tickets in the file), and a test enforces it. On the 80-ticket validation set it reconciles exactly.
- **Audit trail:** `GET /decisions/{ticket_id}` on the API returns every record behind one outcome.

## 2. Risk register

The mitigation column names the control that exists in the code. **[YOU]** Rate likelihood and
impact, and name the accountable person.

| ID | Risk | Mitigation in the design | Evidence it works | Likelihood | Impact | Owner |
|---|---|---|---|---|---|---|
| R-01 | Confident, incorrect answer | Calibrated intent threshold 0.95 (D-03); model may decline; grounding guardrail (citations retrieved, no invented numbers, similarity ≥ 0.60, D-06) | 0 wrong-intent auto answers out of fold; 0 false blocks on 50 live answers; probe claims blocked | [YOU] | [YOU] | [YOU] |
| R-02 | Private data in a reply | Private-data guardrail blocks emails, phones, keys, cards (Luhn), IPs, customer IDs and known customer names; never redact-and-send; independent rescan in metrics | `private_data_in_sent_replies = 0`; tests per pattern | [YOU] | [YOU] | [YOU] |
| R-03 | Customer input treated as instruction | Ticket escaped inside a data block; injection scan **before** any model call (D-07); model flag and output-leak check after | Engineered ticket blocked before generation | [YOU] | [YOU] | [YOU] |
| R-04 | Some customer groups get worse answers | Fairness segments in every run report (tier, region, fluency, channel, length); policy rules apply equally | See section 3 | [YOU] | [YOU] | [YOU] |
| R-05 | Documentation goes stale | Index rebuilds automatically when `documentation.json` changes; every reply cites its article for the writer to trace | Corpus hash test | [YOU] | [YOU] | [YOU] |
| R-06 | Model provider unavailable | Backoff, fallback models, circuit breaker, cache; packets built without a model; `--no-llm` drill | Outage tests; 2026-10-27 quota exhaustion degraded to escalations with no errors | [YOU] | [YOU] | [YOU] |
| R-07 | Latency degrades under load | Local classifier and retrieval (p95 under 25 ms without generation); cache; Prometheus latency p50/p95 panel | Validation run metrics | [YOU] | [YOU] | [YOU] |
| R-08 | Costs rise with volume | Free models only; one model call per auto-routed ticket only; cache; quota exhaustion fails safe to escalation | D-05 | [YOU] | [YOU] | [YOU] |
| R-09 | Commitments about money or timelines | Commitments guardrail (refunds issued, fixes on our side, dates, roadmap); prompt forbids them | Tests; reference answers pass it with no false positives | [YOU] | [YOU] | [YOU] |
| R-10 | Labels used for tuning are noisy | Routing does not depend on the noisy heads (D-04); limits stated in reports | Classifier report | [YOU] | [YOU] | [YOU] |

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

**[YOU]** Review the timings and fill in the "who" column. The steps reference real mechanisms.

| Step | What to do | Who | How long |
|---|---|---|---|
| 1. Detect | Grafana alerts or panels: guardrail blocks spiking, confidence distribution shifting left, pipeline errors above zero, latency p95 over 3 s. Or a complaint naming a reply. | [YOU] | Minutes |
| 2. Contain | Turn on the kill switch: `touch storage/AUTO_RESPOND_DISABLED`. Every following ticket escalates with its packet. | [YOU] | Under 1 minute |
| 3. Assess | Find the affected tickets with `GET /decisions/{ticket_id}`, or query `storage/decisions.db` by run and `prompt_version`. The record shows the prediction, sources, guardrail results and the reason. | [YOU] | 1 hour |
| 4. Notify | Contact the customers who received the affected replies; brief the Head of Support. | [YOU] | Same day |
| 5. Remediate | Fix the article, the prompt (bump its version), the threshold or the guardrail. Rerun the harness on validation and confirm the issue is gone. | [YOU] | 1–2 days |
| 6. Review | Record what happened and the change in the risk register and PRD revision log. Remove the kill-switch file. | [YOU] | 1 week |

## 6. Kill switch

| Question | Answer |
|---|---|
| What is the mechanism? | The file `storage/AUTO_RESPOND_DISABLED`, or `AUTO_RESPOND_ENABLED=false` in the environment. Routing reads it on every ticket. |
| Who is authorised to use it? | [YOU] |
| How long until it takes effect? | The next ticket processed. No restart or deploy is needed for the file. |
| What happens to tickets in flight? | A ticket already past routing finishes its path. Every later ticket escalates with a full packet, and Grafana's kill-switch panel shows 1. |
| How is it tested? | `tests/test_route.py::test_kill_switch_file_stops_automatic_answers` and `test_kill_switch_environment_variable`, on every CI run. |

## 7. Declaration

**[YOU]** Complete this last, in your own words:

- This system must never …
- The mechanism that enforces that is …
- The most likely way it could still cause harm is …
- We would not deploy this without first …
