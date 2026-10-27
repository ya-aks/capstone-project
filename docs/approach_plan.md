# Approach plan: CloudServe support system

Working plan for the capstone. It covers what the data already shows, the system design, how each
acceptance criterion gets met, how evaluation will work, and the three-week schedule.

> **Authorship note.** The figures in section 1 were computed from the supplied datasets with AI
> assistance (declare this in the report). The pack requires the discovery interpretation, problem
> statement and evaluation reflection to be your own judgement. Treat section 1 as evidence to
> verify and interpret, not as conclusions to copy into the workbook.

---

## 1. What the evidence already shows

### From the ticket data (`development_tickets.json`, 500 tickets)

| Observation | Figure | Why it matters for design |
|---|---|---|
| Answerable from existing docs | **71%** of tickets | The answers exist; delivery is the failure. Retrieval is the core of the system. |
| Historically escalated, yet answerable from docs | **49%** of escalations | Roughly half of tier-two load is avoidable with confident retrieval. |
| Labels say must escalate (`must_not_auto_respond`) | **17%** (security_incident, compliance_request, feature_request, unclear_request) | Hard floor on escalation, enforced by policy rather than confidence. |
| Labels say auto-respond is correct (`expected_route`) | **62%** | The ceiling on correct automation. The 60% FCR target sits right at it, and the ≤30% escalation target is **below the 38% the labels require**. Flag this in PRD assumptions. |
| Median resolution by urgency | high **342** min, medium 188, low 132 | Priority inversion: the queue is worked oldest-first, so urgent tickets wait longest. Escalations should be ordered by urgency. |
| Median resolution by tier | enterprise **369** min, business 141, standard 266 | Enterprise is *slowest*, which contradicts the customer interview's claim. |
| CSAT by fluency | non-fluent **3.04**, fluent 2.95 | Contradicts the tier-one agent's claim that non-fluent tickets score worst. |
| Worst channel | docs_comment: FCR 35%, median 466 min, 33% repeat contacts | The most doc-answerable channel performs worst. |
| Ticket length | median 25 words, max 45, no empty bodies | Short inputs: whole-ticket embedding is fine. Malformed-input handling still needs tests (A11). |
| PII or injection in bodies | none found | Guardrail tests need engineered tickets. |

The interview guide promises three factual disagreements settled by data. Candidates: (1) the
enterprise-faster claim (Ravi), (2) the non-fluent-worse-CSAT claim (Sofia), (3) how much of
tier-two's load is avoidable (Daniel says half; Marcus only sees the rate). Verify each yourself.

### Data-quality finding to report

- `development_tickets.json` has only **216 distinct bodies** across 500 tickets.
- **62 of 80** validation tickets are exact body copies of development tickets.
- A classifier therefore scores **100%** on validation, which is meaningless.
- **Consequence:** evaluate with a split grouped by body text, and report scores on unseen wording separately.

### Feasibility spikes (already run)

| Spike | Result |
|---|---|
| Intent: MiniLM embeddings + logistic regression, CV grouped by body | **94%** accuracy on unseen wording (fluent 93%, non-fluent 97%) |
| Raw confidence calibration | **Under-confident**: the 0.4–0.6 band was right 73% of the time. A fixed 0.80 threshold would needlessly escalate most tickets. Calibrate before choosing a threshold. |
| Retrieval: one embedding per whole doc, validation tickets | hit@1 **94%**, hit@3 **96%**, hit@5 98% |

---

## 2. The reframe

The client asked for a chatbot. The evidence points to a **triage-and-assist system**:

1. **Answer automatically** only what the documentation supports, with citations and disclosure that the reply is automated.
2. **Escalate everything else with context:**
   - a summary
   - the predicted intent and the alternatives considered
   - the relevant articles
   - a draft reply
   - what the system was unsure about
3. **Order the human queue by urgency, not age.**

Write the problem statement in your own words in the Stage 1 workbook, then test it against an
interviewee.

---

## 3. System design

```mermaid
flowchart LR
    I[Ingest] --> C[Classify<br/>intent + urgency]
    C --> P{Policy<br/>must-escalate?}
    P -- yes --> E[Escalation packet]
    P -- no --> R[Retrieve]
    R --> RT{Route<br/>confidence + relevance}
    RT -- below threshold --> E
    RT -- above --> G[Generate<br/>cited JSON]
    G --> V{Validate<br/>guardrails}
    V -- block --> E
    V -- pass --> S[Send]
    E & S --> L[(Decision log)]
```

The pipeline is a LangGraph state graph. Every node writes a decision record. Every path ends in
exactly one terminal outcome (`auto_respond`, `escalate` or `block`).

| Component | Design choice | Rationale |
|---|---|---|
| **Ingest** (`src/ingest.py`) | Pydantic `Ticket` model plus per-channel normalisers. Strips control characters. Tolerates missing or empty fields with a `parse_warnings` list. | A2, A11. Channel quirks stop at this boundary. |
| **Classify** (`src/classify.py`) | Local MiniLM embeddings with logistic regression for intent and for urgency. Probabilities calibrated (isotonic, fitted on grouped CV). Returns the top 3 alternatives. Falls back to `unclear_request` at confidence 0 on any error. Model saved to `models/`. | A3, A5. Deterministic, no API calls, no rate limits, ~ms latency. Calibration is a governance condition. |
| **Policy** (`src/route.py`) | Hard rules run before any confidence check: the four must-escalate intents, plus refund/dispute language. | The brief's "never" list becomes code, not a hope. Daniel's billing-dispute concern. |
| **Retrieve** (`src/retrieve.py`) | Chroma with MiniLM embeddings. Compare whole-doc and section-level chunks (Symptoms / Causes / Resolution kept intact). Relevance threshold returns nothing below it. Results carry `doc_id`, chunk id and score. | A4. The Dataset Guide warns against splitting resolution steps. Chunking must be compared and justified. |
| **Route** (`src/route.py`) | Deterministic. Auto-respond only if policy passes, calibrated confidence ≥ τ_c and top retrieval score ≥ τ_r. Thresholds chosen from dev data with the cost of wrong answers weighted above the cost of escalations. Reason text written for a support manager. | A5. The threshold is measured, not assumed. |
| **Generate** (`src/generate.py`) | OpenRouter free model at temperature 0. Ticket text placed in a delimited data block; instructions never interpolated. Strict JSON output: `{answer_sentences:[{text, doc_ids}], unknowns, confidence_note}`. Cache keyed on hash(prompt version, ticket, passages). Exponential backoff on 429/5xx. Timeout leads to escalation with the reason "generation unavailable". | A6, A11. Caching gives reproducibility and protects the free tier. |
| **Validate** (`src/guardrails.py`) | Runs on every draft, can block, and records the result even when it passes. **PII:** emails, keys/tokens, card/account numbers, and any other customer's name from the customer list. **Grounding:** every cited `doc_id` was retrieved, and each sentence is similar enough to its cited passage. **Commitments:** `must_not_claim` phrases (refunds, "fixed on our side", delivery dates). **Instruction integrity:** injection patterns in input or output. **Confidence floor:** a missing score counts as a fail. | A7. Governance Framework §4. |
| **Escalation packet** | Summary, intent with alternatives, sources, draft, unknowns, urgency-based priority. | Daniel: "show its working". Sofia: "a draft and the relevant page". |
| **Decision log** (`src/logging_store.py`) | SQLite, Governance Framework minimum schema. One row per stage plus one outcome row per ticket. Includes `prompt_version` and `requirement_ids`. | A8. Reconciliation is a test. |
| **API** (`src/api.py`) | FastAPI: `POST /tickets`, `GET /health`, `/metrics` (Prometheus). | Interface plus monitoring. |
| **Kill switch** | `AUTO_RESPOND_ENABLED` flag, read on every ticket (file or env), forces escalation. Takes effect without a deploy. | Governance §5. |

### The evaluation harness (`evaluation/harness.py`)

```bash
python -m evaluation.harness --input <any tickets.json> --output evaluation/results/
```

- Processes every ticket. Each ticket is wrapped so an exception becomes a logged escalation, never a dropped ticket. Supports `--offline` (no model calls) for CI and outage tests.
- Writes `metrics.json` and `report.md`. Groups follow Build Spec §4:
  - **Volume:** processed, auto-answered, escalated, blocked
  - **Business:** FCR, response time, escalation rate
  - **Technical:** precision and recall per class, retrieval hit rate, latency p50/p95
  - **Governance:** decisions logged versus tickets, guardrail activations, PII detections, calibration table, fairness segments
- Labels are used only when present, so the hidden set works whatever it contains.

---

## 4. Acceptance criteria to evidence

| # | Met by | Proven by |
|---|---|---|
| A1 clean checkout | README tested by a fresh clone | Rehearsal in week 2 (Build Spec §6) |
| A2 four channels | `ingest.py` normalisers | `test_ingest.py`: one fixture per channel |
| A3 intent + urgency + confidence | `classify.py` | Test that confidence is in [0,1] and alternatives are present |
| A4 resolvable sources | `retrieve.py` returns `doc_id`s from the corpus | Test that every returned id exists in `documentation.json` |
| A5 deterministic routing | Local classifier plus fixed thresholds | Test: same ticket twice gives the identical decision |
| A6 citations resolve | Generation JSON with `doc_ids` checked against retrieved set | Grounding guardrail plus test |
| A7 a blocking guardrail | `guardrails.py` | Engineered PII and injection tickets get blocked |
| A8 complete log | `logging_store.py` | Test: logged outcomes equal tickets processed |
| A9 unattended full run | Harness with per-ticket isolation | Validation run, then a fresh-clone run |
| A10 automatic metrics | Harness report | File exists with all Build Spec §4 fields |
| A11 graceful failure | Backoff, timeouts, offline mode, empty retrieval, malformed input | Tests that inject each failure, including no network |
| A12 one test command | `python -m pytest tests/ -v` | CI on every push |

---

## 5. Evaluation plan

- **Splits:** grouped-by-body CV on dev for threshold selection and calibration. Validation is reported twice: all 80, and the 18 with unseen wording. State plainly that these are validation figures.
- **Business metrics:**
  - FCR = auto-responded *and* correctly routed, divided by total. Wrong auto-answers count against it.
  - Escalation rate.
  - System time-to-first-reply compared with the `history` baseline.
- **Technical metrics:**
  - per-class precision and recall, with a confusion matrix
  - retrieval hit@k against `expected_doc_ids`
  - citation accuracy
  - latency p50/p95, reported separately for the local path (classify/route) and end-to-end including generation
- **Hallucination and CSAT proxy:**
  - Score 50 or more auto-answers against `ground_truth_responses.json` (`must_mention` coverage, `must_not_claim` violations).
  - Then a two-assessor human review with an agreement rate. **This needs a second person.**
- **Governance metrics:**
  - zero PII in outbound text
  - log reconciliation
  - calibration table (target within 5 pts)
  - fairness across tier, region, fluency and ticket length (target < 5 pt gap). Non-fluent retrieval is the expected weak spot.
- **The sentence the report needs:** "these figures should be treated with caution because" the validation set largely duplicates the training wording.

---

## 6. Schedule (three weeks, relative days)

| When | Work | Exit check |
|---|---|---|
| **W1 D1–3** | Read the pack. Fill the Stage 1 workbook from the transcripts and these data figures. Resolve the three disagreements with data. Write the problem statement and test it on an "interviewee". | Workbook complete, problem statement written in your own words |
| **W1 D4–5** | PRD v1 (every FR traced to evidence). Risk register draft. Decide the decision-log schema. | PRD v1 |
| **W2 D1** | Sprint plan (Stage 4) with a drop list. Prompt library (Stage 3) starts. Ingest built. | Normalised ticket printed per channel |
| **W2 D2** | Retrieval plus the chunking comparison | Known query returns the right passage |
| **W2 D3** | Classifier, calibration, routing, decision log | 20 tickets, every decision has a reason |
| **W2 D4** | Generation, guardrails, escalation packet | Engineered ticket is blocked |
| **W2 D5** | Harness plus the full unattended validation run (**the gate**) | Metrics report appears unattended |
| **W3 D1–2** | Fresh-clone rehearsal, failure injection tests, PRD revision plus Stage 5 log | A1–A12 all green |
| **W3 D2–3** | Governance framework, monitoring (Prometheus/Grafana via docker-compose), CI | Dashboard shows a run |
| **W3 D3–5** | Report, video (first take mid-week), effort log, packaging checklist | Archive named and checked |

The effort log gets an entry every second day from day one.

**Drop list if behind:** Grafana dashboard polish, LLM-judged quality scoring, urgency model (fall
back to rules), section-level chunking comparison beyond two configs. **Never drop:** harness,
guardrail blocking, decision log, failure handling.

---

## 7. Decisions you need to make

1. **Deadline.** The pack says 13 September with no year. Confirm the real date and set the calendar.
2. **Model.** Pick a free OpenRouter (or Groq) model and confirm its rate limits. With a local classifier, only generation calls the API: about one call per auto-answer, roughly 60–75 per 120 tickets, all cached.
3. **Policy scope.** Should `data_residency` and billing disputes always escalate, as Daniel urges? The labels mark 72% of data_residency as auto. Deviating from the labels lowers measured routing accuracy, so it must be justified in the PRD.
4. **Escalation target.** The ≤30% target conflicts with labels that require 38%. Decide how the PRD states this to the client.
5. **Second assessor** for the hallucination review.
