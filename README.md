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
- If `embeddings.provider: openai`, export `OPENAI_API_KEY` (locally via `.env`, Lambda env var, or your secret manager)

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
Populate a pgvector table (e.g. `post_embeddings_openai` from `0005_embeddings_openai.sql`) once the migrations are applied:
```bash
source .venv/bin/activate
PYTHONPATH=src python scripts/backfill_embeddings.py \
  --batch-size 200 \
  --max-posts 1000  # optional cap during testing
```
- Reads Reddit posts/comments from Supabase, builds the “post-with-thread” prompt, embeds with the configured provider (OpenAI `text-embedding-3-*` by default), and writes to the configured pgvector table.
- Respects `embeddings.*` config settings (depth, comment cap, char cap, batch size, timeout, retries).
- Use `--dry-run` to preview without writing.

Ad-hoc semantic probe against the staging table:
```bash
source .venv/bin/activate
PYTHONPATH=src python scripts/semantic_probe.py "find econ news"
```
- Embeds the query via the configured provider (OpenAI when `provider: openai`), hits the configured search RPC (`embeddings.search_rpc`), and prints the top matches (with optional `--subreddit`, `--limit`, `--threshold`).

## Development
- Lint, types, tests:
```bash
ruff check . && mypy src && pytest -q
```