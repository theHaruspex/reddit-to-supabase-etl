-- Ensure pgvector extension is available
create extension if not exists vector;

create table if not exists public.post_embeddings_staging (
  embedding_id       bigserial primary key,
  post_id            text not null references public.posts(id),
  run_id             text,
  model              text not null,
  kind               text not null default 'post_with_thread',
  subreddit          text not null,
  created_utc        timestamptz not null,
  score              integer,
  num_comments       integer,
  text_for_embedding text not null,
  embedding          vector(384) not null,
  created_at         timestamptz not null default now()
);

create index if not exists post_embeddings_staging_hnsw
  on public.post_embeddings_staging
  using hnsw (embedding vector_cosine_ops);

create or replace function public.search_post_embeddings_staging(
  p_query_embedding vector(384),
  p_match_limit integer default 5,
  p_match_threshold double precision default 1.0,
  p_subreddit text default null
)
returns table (
  embedding_id bigint,
  post_id text,
  run_id text,
  model text,
  kind text,
  subreddit text,
  created_utc timestamptz,
  score integer,
  num_comments integer,
  text_for_embedding text,
  embedding vector(384),
  distance double precision
)
language sql
stable
as $$
  select
    pes.embedding_id,
    pes.post_id,
    pes.run_id,
    pes.model,
    pes.kind,
    pes.subreddit,
    pes.created_utc,
    pes.score,
    pes.num_comments,
    pes.text_for_embedding,
    pes.embedding,
    pes.embedding <#> p_query_embedding as distance
  from public.post_embeddings_staging pes
  where (p_subreddit is null or pes.subreddit = p_subreddit)
    and pes.embedding <#> p_query_embedding <= p_match_threshold
  order by pes.embedding <#> p_query_embedding
  limit p_match_limit
$$;

