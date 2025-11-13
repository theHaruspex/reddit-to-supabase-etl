-- OpenAI-powered embeddings pilot table (1536-dim for text-embedding-3-small)
create extension if not exists vector;

create table if not exists public.post_embeddings_openai (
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
  embedding          vector(1536) not null,
  created_at         timestamptz not null default now()
);

alter table public.post_embeddings_openai
  add constraint post_embeddings_openai_unique unique (post_id, model, kind);

create index if not exists post_embeddings_openai_hnsw
  on public.post_embeddings_openai
  using hnsw (embedding vector_cosine_ops);

create or replace function public.search_post_embeddings_openai(
  p_query_embedding vector(1536),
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
  embedding vector(1536),
  distance double precision
)
language sql
stable
as $$
  select
    peo.embedding_id,
    peo.post_id,
    peo.run_id,
    peo.model,
    peo.kind,
    peo.subreddit,
    peo.created_utc,
    peo.score,
    peo.num_comments,
    peo.text_for_embedding,
    peo.embedding,
    peo.embedding <#> p_query_embedding as distance
  from public.post_embeddings_openai peo
  where (p_subreddit is null or peo.subreddit = p_subreddit)
    and peo.embedding <#> p_query_embedding <= p_match_threshold
  order by peo.embedding <#> p_query_embedding
  limit p_match_limit
$$;
