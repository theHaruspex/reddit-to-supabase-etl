-- Post embeddings table to store semantic vectors for posts plus discussion
create table if not exists public.post_embeddings (
  embedding_id bigserial primary key,
  post_id text not null references public.posts(id) on delete cascade,
  run_id text references public.runs(run_id) on delete set null,
  model text not null,
  kind text not null,
  subreddit text not null,
  created_utc text,
  score integer,
  num_comments integer,
  text_for_embedding text not null,
  embedding double precision[],
  created_at timestamptz not null default now(),
  unique (post_id, model, kind)
);

create index if not exists post_embeddings_post_id_idx on public.post_embeddings (post_id);
create index if not exists post_embeddings_run_id_idx on public.post_embeddings (run_id);

