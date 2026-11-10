# Architecture

The system answers support tickets automatically only when the documentation supports the answer,
cites where every statement came from, and escalates everything else with the context a person
needs. Every decision it takes is written to a log that can be audited later.

## The path of one ticket

```mermaid
flowchart TD
    A[Ticket from email, chat, docs comment or forum] --> B[Ingest<br/>one shape for every channel]
    B --> C[Classify<br/>intent, urgency, calibrated confidence]
    C --> D[Retrieve<br/>matching documentation articles]
    D --> E{Route}
    E -- kill switch on / policy intent / urgent incident /<br/>no relevant docs / confidence below 0.95 --> X[Escalate with packet]
    E -- confident --> F{Ticket tries to<br/>redirect the system?}
    F -- yes --> Y[Block, escalate with packet]
    F -- no --> G[Generate<br/>cited answer, or 'docs do not answer this']
    G -- declined / provider down / unreadable --> X
    G -- draft --> H{Five guardrails}
    H -- any fails --> Y
    H -- all pass --> S[Send reply with sources<br/>and automated-reply notice]
    X & Y & S --> L[(Decision log<br/>one outcome per ticket)]
```

## Components

| Component | File | What it does | Acceptance criteria |
|---|---|---|---|
| Ingest | `src/ingest.py` | Normalises all four channels into one `Ticket`. Never raises: repairs bad fields and records `parse_warnings`. Keeps the original record for audit. | A2, A11 |
| Classify | `src/classify.py` | Logistic regression over MiniLM sentence embeddings, for intent (22 classes), urgency and answerability. Temperature-scaled on out-of-fold scores grouped by ticket body. Returns the top-3 alternatives, and a fallback if it cannot classify. | A3 |
| Retrieve | `src/retrieve.py` | Chroma index of the 29 articles, one passage per article. Best passage per document, ranked deterministically. Passages below 0.30 similarity are dropped. | A4 |
| Route | `src/route.py` | Deterministic rules in a fixed order. The first that applies decides, with a reason a support manager can read. P1–P3 priority for escalations. | A5 |
| Generate | `src/generate.py`, `src/llm.py`, `prompts/build/generate_answer.md` | Free OpenRouter model with fallbacks, cache, backoff and a circuit breaker. Ticket text sits in an escaped data block. The model returns JSON sentences with citations, or declines. The reply is assembled in code. | A6, A11 |
| Validate | `src/guardrails.py` | Confidence floor, instruction integrity (also before generation), private data, grounding and commitments. Any failure blocks. | A7 |
| Escalation packet | `src/escalation.py` | Summary, priority, intent and alternatives, urgency, what the system was unsure about, sources and any draft. Built without a model call. | — |
| Decision log | `src/logging_store.py` | SQLite. One record per stage, and exactly one outcome per ticket. | A8 |
| Harness | `evaluation/harness.py`, `evaluation/metrics.py` | `--input`/`--output` unattended run. Writes results, `metrics.json` and `report.md`. | A9, A10 |
| API | `src/api.py` | `POST /tickets`, `GET /health`, `GET /decisions/{id}`, `GET /metrics`. | — |
| Monitoring | `src/monitoring.py`, `monitoring/`, `docker-compose.yml` | Prometheus counters and histograms, scraped into a provisioned Grafana dashboard. | — |

## Layers

Three layers keep the system testable. Each provider can be swapped, or faked in tests, without
touching the logic that depends on it.

- **Interface:** the API and the harness. Both call `Pipeline.handle`, which turns any exception into a logged escalation.
- **Logic:** ingest, classify, route, generate, guardrails and escalation. These are pure decisions over data.
- **Providers and persistence:** the embedding model, Chroma, the model provider client, the response cache, the decision log and Prometheus.

## Failure behaviour (A11)

| Condition | What happens |
|---|---|
| Malformed ticket: missing fields, wrong types, not an object, empty body | Ingest repairs it and records warnings. An empty ticket falls back to `unclear_request` and escalates. |
| No relevant documentation | Retrieval returns nothing, and routing escalates with `no_relevant_docs`. |
| Model rate limited | Exponential backoff honouring Retry-After, then the next fallback model. |
| Daily quota exhausted, provider down, no network, bad key | The circuit breaker opens and tickets escalate immediately with a full packet. `--no-llm` drills this. |
| Model returns unreadable output | Escalates with `invalid_output`. |
| Any unexpected exception | `Pipeline.handle` escalates at P1 and still writes the outcome record. |
| Automatic answering must stop now | Create `storage/AUTO_RESPOND_DISABLED`. The next ticket escalates, with no restart. |

## Where the thresholds come from

Every number the system decides with was chosen from development data. The evidence is recorded
in [decisions.md](decisions.md):

- chunking strategy: D-01
- retrieval floor 0.30: D-02
- routing threshold 0.95 and incident urgency 0.30: D-03, with [threshold_selection.md](threshold_selection.md)
- why answerability is not used to route: D-04, with [classifier_report.md](classifier_report.md)
- model and failure handling: D-05
- grounding 0.60: D-06
- blocking injection before generation: D-07
- sending by default, with a review mode that holds answers for an agent: D-11
