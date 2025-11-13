# Database Schema

This schema preserves a history of runs while keeping posts/comments idempotent and adds optional embeddings (including a pilot staging table backed by pgvector) to enrich search.

## Narrative
- Each probe execution writes a row to `runs` summarizing configuration and counts.
- Content tables `posts` and `comments` store the latest normalized fields per item (upsert on ID).
- `post_embeddings` captures semantic vectors for each post (and optional run context) so downstream systems can perform similarity search without re-deriving text.
- Link tables `runs_posts` and `runs_comments` record which items were included in a given run (PK on the pair), enabling historical queries.

## ERD (Mermaid)
See `schema/erd.mmd` for a raw diagram file. A textual ERD is:
- runs 1..* runs_posts
- runs 1..* runs_comments
- posts 1..* runs_posts
- comments 1..* runs_comments
- posts 1..* post_embeddings
- runs 0..* post_embeddings (optional link via `run_id`)

Columns are defined in the DDL.

## Idempotency (ON CONFLICT)
- `runs(run_id)` updates elapsed and counts.
- `posts(id)` updates score, num_comments, retrieved_at.
- `comments(id)` updates score, retrieved_at.
- `post_embeddings(post_id, model, kind)` updates vector/text/metadata while keeping a single row per post/model/kind triple.
- `runs_posts(run_id, post_id)` DO NOTHING.
- `runs_comments(run_id, comment_id)` DO NOTHING.
- `comments.link_id, created_utc, id` index supports keyset pagination for embeddings backfill (`fetch_comments_page` function).

## Applying DDL
- Apply `schema/sql/0001_init.sql` for the core tables, then `schema/sql/0002_embeddings.sql` for the production embeddings table.
- Apply `schema/sql/0003_comments_indexes.sql` to migrate timestamps, create composite/partial indexes, and expose the `fetch_comments_page` RPC (used for keyset pagination).
- Apply `schema/sql/0004_embeddings_staging.sql` to enable pgvector (if needed), create the pilot `post_embeddings_staging` table, and build an HNSW index for cosine search (384-dim Sentence-Transformers).
- Apply `schema/sql/0005_embeddings_openai.sql` for the OpenAI-backed `post_embeddings_openai` table (1536-dim by default) and the matching `search_post_embeddings_openai` RPC.
- Use the Supabase SQL editor or a psql connection with DDL privileges.

## Embeddings table notes
- `text_for_embedding` stores the exact prompt text submitted to the embedding service (useful for auditing and re-generation).
- Production `post_embeddings` stores vectors as `double precision[]`; the pilot `post_embeddings_staging` table uses `vector(384)` (pgvector) with an HNSW cosine index.
- `post_embeddings_openai` mirrors the staging layout but allocates `vector(1536)` (default for `text-embedding-3-small`) and exposes the `search_post_embeddings_openai` RPC for cosine ANN search.
- `kind` is a free-form tag that defaults to `post_with_thread` to distinguish future embedding strategies.
- Supabase helper function `fetch_comments_page` (added in `0003_comments_indexes.sql`) returns paginated comment slices ordered by `created_utc`, enabling keyset pagination in backfill scripts.
- RPC `search_post_embeddings_staging` (added in `0004_embeddings_staging.sql`) performs cosine ANN search over the staging table for quick semantic pilots; `search_post_embeddings_openai` (added in `0005_embeddings_openai.sql`) targets the OpenAI embeddings table.


## Sample queries
- Latest top posts in a run:
```sql
select p.id, p.title, p.score
from runs r
join runs_posts rp on rp.run_id = r.run_id
join posts p on p.id = rp.post_id
where r.run_id = '20251005_045125'
order by p.score desc
limit 20;
```

- Comments count per run:
```sql
select r.run_id, count(*) as comments
from runs r
join runs_comments rc on rc.run_id = r.run_id
group by r.run_id
order by r.started_at desc;
```

- Embeddings generated for a run:
```sql
select e.embedding_id, e.post_id, e.model, e.kind, e.created_at
from post_embeddings e
where e.run_id = '20251005_045125'
order by e.created_at desc;
```
