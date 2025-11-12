# Supabase Comment Fetch Timeouts

## Context
- The backfill script (`scripts/backfill_embeddings.py`) reads historical posts/comments from Supabase to populate the new `post_embeddings` table.
- Each batch fetches posts from `public.posts`, then retrieves associated comments from `public.comments`.
- Supabase/PostgREST enforces a statement timeout; long-running queries are cancelled with `code: 57014`.

## Current Logic
- Posts are fetched in batches (default `--batch-size 100`).
- For each post, the script fetches comments by querying `link_id` in `{post_id, t3_<post_id>}`.
- Pagination uses `.range(start, start + page_size - 1)` ordered by `created_utc`.
- Page size defaults to `cfg.embeddings.max_comments * 5` (e.g., 250 when `max_comments=50`).

## Observed Issue
- Large comment threads still trigger Supabase timeouts even with pagination.
- Example error during dry-run (batch size 50, page size 250):
  - `HTTP 500 Internal Server Error`
  - Message: `canceling statement due to statement timeout`
  - Query: `comments?select=*&link_id=eq.1nya3s2&order=created_utc.asc&offset=0&limit=250`

## Attempts So Far
1. **Initial approach**: fetched comments for multiple posts in one `.in_('link_id', [...])` call. Result: immediate timeouts when posts had many comments.
2. **Refined approach**: fetch per post with pagination. Result: still timing out on threads with large comment counts even for the first page.
3. **Batch tuning**: lowered post batch size (`--batch-size 2`); timeouts persisted because single-thread comment fetch remained heavy.

## Potential Mitigations to Explore
- Further reduce comment page size (e.g., 50 or 100) and loop more times.
- Add server-side indexes (e.g., index on `comments(link_id, created_utc)`).
- Introduce back-off/delay between page requests to respect server limits.
- Use server-side functions/RPCs to stream comments more efficiently.
- Pre-filter comments (e.g., by score) if embedding doesn’t require full thread.
- Request Supabase to adjust timeout or use dedicated Postgres access for heavy queries.

## Next Steps
- Research Supabase/PostgREST timeout configuration and pagination limits.
- Benchmark smaller `limit` values to find a safe threshold.
- Consider restructuring backfill to query comments directly from Postgres or via Supabase storage functions.

## Implemented Fixes (ongoing)
- `schema/sql/0003_comments_indexes.sql` converts `created_utc` columns to `timestamptz`, adds composite indexes on `(link_id, created_utc, id)`, and introduces the `fetch_comments_page` RPC for keyset pagination with depth filtering.
- `scripts/backfill_embeddings.py` now calls the RPC, requesting only the needed fields, enforcing `depth <= 3`, and paginating via `(created_utc, id)` cursors up to `embeddings.max_comments` per post.
- Further validation pending: rerun dry-run backfill after applying the migration in Supabase to confirm that the new plan stays below the statement timeout.
