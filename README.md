# Reddit → Supabase ETL

CLI tools to probe Reddit listings with PRAW, stream results to JSONL, and summarize request costs.

## Setup
1) Python 3.12 and a venv
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

2) Configure credentials and defaults
- Copy `.env.example` to `.env` and set:
  - `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`
- Edit `config.yaml` (user_agent should include your Reddit username)

## Run
```bash
reddit-probe
```
- Hello CLI:
```bash
reddit-researcher
```

## Outputs
This pipeline no longer writes local files; results are upserted idempotently to Supabase.

## Embedding Backfill
Populate the pilot pgvector staging table (`post_embeddings_staging`) once the migrations are applied:
```bash
source .venv/bin/activate
PYTHONPATH=src python scripts/backfill_embeddings.py \
  --batch-size 200 \
  --max-posts 1000  # optional cap during testing
```
- Reads Reddit posts/comments from Supabase, builds the “post-with-thread” prompt, embeds with Sentence-Transformers (default `all-MiniLM-L6-v2`), and writes to `post_embeddings_staging`.
- Respects `embeddings.*` config settings (depth, comment cap, char cap, batch size, device).
- Use `--dry-run` to preview without writing.

Ad-hoc semantic probe against the staging table:
```bash
source .venv/bin/activate
PYTHONPATH=src python scripts/semantic_probe.py "find econ news"
```
- Embeds the query locally, hits the `search_post_embeddings_staging` RPC, and prints the top matches (with optional `--subreddit`, `--limit`, `--threshold`).

## Development
- Lint, types, tests:
```bash
ruff check . && mypy src && pytest -q
```