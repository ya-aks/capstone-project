# Capstone Project: CloudServe support system

The brief, workbooks and datasets are in [`Capstone_Pack/`](Capstone_Pack/). Start with
[`Capstone_Pack/01_Read_First/README.md`](Capstone_Pack/01_Read_First/README.md).

## Setup

Requires Python 3.11 (3.10+ works; CI uses 3.11) and about 2 GB of disk for the environment and embedding model.

```bash
git clone https://github.com/ya-akshay/capstone-project.git
cd capstone-project
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `OPENROUTER_API_KEY` to your own key. `.env` is gitignored; never commit a key.

Check the environment (Python, packages, datasets, embedding model, Chroma, SQLite, and one model call):

```bash
python scripts/check_setup.py
```

## Running

Print one normalised ticket per channel:

```bash
python -m src.ingest --input Capstone_Pack/05_Datasets/validation_tickets.json
```

Build the documentation index (built automatically on first use too; the first run downloads the
~90 MB embedding model) and query it:

```bash
python -m src.retrieve --build
python -m src.retrieve --query "my deployment keeps dying"
```

Rerun the chunking comparison behind decisions D-01 and D-02 in [docs/decisions.md](docs/decisions.md):

```bash
python -m evaluation.chunking_comparison --input Capstone_Pack/05_Datasets/development_tickets.json --output docs/chunking_comparison.md
```

Process a full tickets file unattended. Any file with the ticket schema works. Each run writes
`results.jsonl`, `metrics.json` and `report.md` to its own timestamped folder under `--output`:

```bash
python -m evaluation.harness --input Capstone_Pack/05_Datasets/validation_tickets.json --output evaluation/results/
```

## Tests

```bash
python -m pytest tests/ -v
```

## Dependencies

`requirements.txt` is a fully pinned lock generated from `requirements.in`. To change a dependency, edit
`requirements.in` and regenerate:

```bash
uv pip compile requirements.in --universal --python-version 3.11 --index-strategy unsafe-best-match --emit-index-url -o requirements.txt
```
