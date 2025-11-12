-- Migrate created_utc columns to timestamptz and add supporting indexes/functions

alter table if exists public.comments
    alter column created_utc type timestamptz using created_utc::timestamptz;

alter table if exists public.posts
    alter column created_utc type timestamptz using created_utc::timestamptz;

create index if not exists comments_link_created_idx
    on public.comments (link_id, created_utc, id);

create index if not exists comments_link_created_depth_idx
    on public.comments (link_id, created_utc, id)
    where depth <= 3;

create or replace function public.fetch_comments_page(
    p_link_id text,
    p_after_created timestamptz,
    p_after_id text,
    p_limit integer,
    p_max_depth integer
)
returns setof public.comments
language sql
stable
as $$
    select *
    from public.comments
    where link_id = p_link_id
      and depth <= coalesce(p_max_depth, depth)
      and (
        p_after_created is null
        or created_utc > p_after_created
        or (created_utc = p_after_created and id > coalesce(p_after_id, ''))
      )
    order by created_utc asc, id asc
    limit p_limit;
$$;

