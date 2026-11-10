# CloudServe support triage

An AI support system for CloudServe Solutions. It answers a ticket automatically only when the
company's own documentation supports the answer, cites the article behind every sentence, and
escalates everything else to a person with a summary, the relevant articles, a priority and a
note of what it was unsure about. Every decision is logged and can be audited.

The brief, workbooks and datasets are in [`Capstone_Pack/`](Capstone_Pack/). How the system works
is in [docs/architecture.md](docs/architecture.md), and why each threshold has the value it does is
in [docs/decisions.md](docs/decisions.md).

## Requirements

- macOS, Linux or Windows with **Python 3.11**. This is the tested version, and CI uses it. Python 3.10 or later should work.
- Git, and about 3 GB of free disk for the environment and the embedding model.
- Optional: a free [OpenRouter](https://openrouter.ai/) API key, for generated answers. Without one, the system still runs end to end and escalates every ticket it would have answered.
- Optional: Docker, for the Prometheus and Grafana dashboard.

## Setup

```bash
git clone https://github.com/ya-aks/capstone-project.git
cd capstone-project
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Edit `.env` and replace `your_key_here` with your OpenRouter key. `.env` is gitignored, so never
commit a key.

Check the environment. The first run downloads the embedding model (about 90 MB), builds the
documentation index and trains the classifier, which takes about a minute:

```bash
python scripts/check_setup.py
```

Every line should read `ok`. Add `--skip-llm` if you have no key.

## Run the full evaluation, unattended

```bash
python -m evaluation.harness --input Capstone_Pack/05_Datasets/validation_tickets.json --output evaluation/results/
```

- `--input` takes any file with the ticket schema: a JSON array, `{"tickets": [...]}`, or JSON Lines.
- Each run writes a timestamped folder under `--output` with three files:
  - `results.jsonl`: one outcome per ticket, with the reply or the escalation packet
  - `metrics.json`
  - `report.md`: volume, business, technical and governance figures, including fairness segments and calibration
- Decisions are logged to `storage/decisions.db`.
- Options:
  - `--decision-log PATH` writes the decision log somewhere else.
  - `--no-llm` runs an outage drill: the model provider is never called, so every would-be answer escalates.
  - `--metrics-port 8001` exposes Prometheus metrics during the run.

A small demonstration set has one ticket per channel, a must-escalate ticket, a guardrail trigger
and a malformed ticket:

```bash
python -m evaluation.harness --input data/sample_tickets.json --output evaluation/results/scratch/
```

## Run the API

```bash
python -m src.api
```

The API serves on http://localhost:8000. Interactive docs are at http://localhost:8000/docs.

- `POST /tickets`: one ticket object, or a list. Returns the outcome, with the reply or the escalation packet.
- `GET /decisions/{ticket_id}`: the audit trail behind an outcome.
- `GET /health`: model, index, kill-switch and provider status.
- `GET /metrics`: Prometheus metrics.

```bash
curl -X POST localhost:8000/tickets -H 'Content-Type: application/json' \
     -d '{"ticket_id": "T-1", "channel": "chat", "body": "one of our production keys started returning 401"}'
```

## Tests

```bash
python -m pytest tests/ -v
```

The suite never calls the model provider: tests use the fakes in `tests/fakes.py`. CI runs it on
every push, along with lint and an unattended `--no-llm` run over the validation set.

## Monitoring

With the API, or a harness run with `--metrics-port 8001`, running on the host:

```bash
docker compose up -d
```

- **Prometheus:** http://localhost:9090
- **Grafana:** http://localhost:3000 (admin / admin). The dashboard is under CloudServe → *CloudServe support triage*.
- **Panels:** throughput by channel and outcome, auto-answer share, latency p50/p95, guardrail blocks, the confidence distribution, routing rules, generation status, escalation priority and the kill switch.

`docker compose down` stops the stack.

## Kill switch

Create `storage/AUTO_RESPOND_DISABLED`, or set `AUTO_RESPOND_ENABLED=false`, and every ticket
escalates from the next one onwards. The file needs no restart. Delete it to resume.

## Delivery mode: send or review

`AUTO_RESPOND_MODE` in `.env` decides what happens to an answer that passes routing, generation
and every guardrail:

- **`send`** (default, and what the evaluation gate measures): the reply goes to the customer at once. Its closing line says it was drafted automatically and sent without a person reviewing it, that the articles it relies on are listed under Sources, and that replying reaches the support team.
- **`review`**: nothing is sent. The ticket ends as `draft_for_review`, with the same packet an escalation gets: summary, cited pages, and the draft with status "awaiting agent approval". The draft's closing line says a member of the support team checked it, which is true only because it is never sent until an agent approves it.

`REVIEW_TIERS=enterprise` (comma-separated) holds answers for those customer tiers in review
whatever the mode. Both settings are read at startup. `GET /health` reports them. Every outcome
record in the decision log carries `delivery_mode`, `requires_agent_approval` and
`sent_to_customer`. The metrics report counts drafts in `drafted_for_review`, apart from sent and
escalated tickets. `first_contact_resolution_pct` counts only replies sent with no person
involved, so it is 0 in review mode. `first_contact_resolution_if_drafts_approved_pct` shows the
ceiling if agents approve every draft. See [D-11](docs/decisions.md#d-11-answers-are-sent-by-default-and-held-for-an-agent-in-review-mode).

## Model provider

- **Default:** free models on OpenRouter, set by `MODEL_NAME` and `MODEL_FALLBACKS` in `.env`.
- **Quota:** a free OpenRouter key allows about 50 free-model requests a day. Answers are cached in `storage/llm_cache.db`, so reruns do not spend it.
- **Groq instead:** set `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_API_KEY` to a Groq key, and a Groq `MODEL_NAME`.
- **When the provider is unavailable or the quota runs out:** tickets escalate with a full packet. The run never stops.

## Rebuilding the analysis

Each command regenerates a report in `docs/`:

```bash
python -m src.retrieve --build
python -m src.classify --train
python -m evaluation.chunking_comparison --input Capstone_Pack/05_Datasets/development_tickets.json --output docs/chunking_comparison.md
python -m evaluation.threshold_selection --output docs/threshold_selection.md
```

## Project structure

```
src/            ingest, classify, retrieve, route, generate, guardrails, escalation, logging_store,
                pipeline, llm, monitoring, api, config
prompts/        versioned prompt library and its register (prompts/README.md)
tests/          pytest suite, with fake model providers
evaluation/     harness, metrics, chunking and threshold studies; results/ holds recorded runs
docs/           architecture, decisions, governance, analysis reports, approach plan
data/           small demonstration sample
monitoring/     Prometheus config and the provisioned Grafana dashboard
scripts/        environment check
storage/        generated at runtime (index, model, decision log, cache); never committed
Capstone_Pack/  the brief, workbooks and datasets as supplied
```

## Dependencies

`requirements.txt` is a fully pinned lock generated from `requirements.in`. It installs CPU-only
PyTorch on Linux to keep CI and clean installs small. To change a dependency, edit
`requirements.in` and regenerate:

```bash
uv pip compile requirements.in --universal --python-version 3.11 --index-strategy unsafe-best-match --emit-index-url -o requirements.txt
```

## Attribution

- **Code:** written with AI assistance from Claude Code (Anthropic, Claude Opus 5.5), under the author's direction and review. Commits made with it carry a `Co-Authored-By` trailer. The report's AI-use declaration covers what was generated and what was changed.
- **Libraries:** LangChain text splitters, Chroma, sentence-transformers (all-MiniLM-L6-v2), scikit-learn, FastAPI, Prometheus client, pydantic and the other packages listed in `requirements.txt`, each under its own licence.
- **Datasets and brief:** supplied in `Capstone_Pack/` by the course.
