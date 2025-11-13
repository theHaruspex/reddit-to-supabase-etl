# Config

Load and validate configuration from `.env` and `config.yaml`.

## How it works
- `config.py` loads `.env` (if present), then parses `config.yaml`.
- Expands `${ENV_VAR}` placeholders in YAML.
- Produces `AppConfig` with sections:
  - `reddit`: `client_id`, `client_secret`, `user_agent`
- `probe`: `subreddit`, `listing`, `post_limit`, `comment_sample`, `replace_more_limit`, `qpm_cap`, `raw_json`
- `supabase`: `enabled`, `url`, `key`, `schema`
- `embeddings`:
  - `enabled`: toggle the feature
  - `provider`: `"local"` (Sentence-Transformers) or `"openai"`
  - `table`: pgvector table to upsert rows into
  - `model_name`: sentence-transformers model or OpenAI embedding model id
  - `dimensions`: optional override (e.g. 1024 for `text-embedding-3-large` with reduction)
  - `max_comments`, `max_depth`, `max_chars`: controls for the thread text builder
  - `batch_size`: texts per embedding request
  - `device`: only used for the local provider
  - `timeout_s` / `max_retries`: HTTP call settings for OpenAI
  - `pilot_run`: flag used by backfill tools
  - `search_rpc`: Stored procedure name used by the semantic probe

## Environment keys
- `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`
- `SUPABASE_URL`, `SUPABASE_KEY`
- Optional: override embeddings defaults with environment expansion in YAML if needed.

## Tips
- Keep secrets out of git; `.env` is ignored.
- Use a descriptive `user_agent` with your Reddit username.
- Disable embeddings (`embeddings.enabled: 0`) if you don't have an embedding provider hooked up yet.
- For the pgvector pilot, point `embeddings.table` to `post_embeddings_staging`, keep `model_name` aligned with the Sentence-Transformers model you deploy (default `sentence-transformers/all-MiniLM-L6-v2`), and set `pilot_run: 1` while backfilling.
