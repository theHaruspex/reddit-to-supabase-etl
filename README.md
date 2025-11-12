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
Populate historical embeddings after enabling the new `post_embeddings` table:
```bash
source .venv/bin/activate
PYTHONPATH=src python scripts/backfill_embeddings.py \
  --batch-size 200 \
  --max-posts 1000  # optional
```
- Reads Reddit posts/comments already stored in Supabase and upserts embeddings.
- Respects `embeddings.*` config settings (depth, comment cap, model name).
- Use `--dry-run` to preview without writing.

## Development
- Lint, types, tests:
```bash
ruff check . && mypy src && pytest -q
```

## CI/CD (GitHub Actions) Secrets
- Set repository Secrets (Settings → Secrets and variables → Actions):
  - `AWS_ACCESS_KEY_ID`
  - `AWS_SECRET_ACCESS_KEY`
  - Optional: `AWS_REGION` (e.g. `us-east-2`) if not constant in workflow
  - The IAM user must have permissions to update your Lambda function (see policy example below)

Example minimal IAM policy for one function (adjust Region/Account/FunctionName):
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "lambda:UpdateFunctionCode",
        "lambda:GetFunction",
        "lambda:GetFunctionConfiguration"
      ],
      "Resource": "arn:aws:lambda:us-east-2:123456789012:function:your-function-name"
    }
  ]
}
```

## Notes
- Rate limiting enforced (token-bucket) with backoff helpers.
- Telemetry captures timings and parses X-Ratelimit-* headers when available.

## Table of Contents
- Module docs
  - [apis/reddit](src/reddit_researcher/apis/reddit/README.md)
  - [apis/supabase](src/reddit_researcher/apis/supabase/README.md)
  - [core](src/reddit_researcher/core/README.md)
  - [config](src/reddit_researcher/config/README.md)
  - [cli](src/reddit_researcher/cli/README.md)
- Database schema
  - [schema/README.md](schema/README.md)
  - [schema/erd.mmd](schema/erd.mmd)
