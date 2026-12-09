-- Refine, part 2 (2026-12-07): albums Toni makes on the page, and per-save bin suggestions.

-- Albums that exist before any save is in them (inbox.folder only knows folders in use).
create table if not exists public.refine_album (
  id bigint generated always as identity primary key,
  name text not null unique,
  note text,
  created_at timestamptz not null default now()
);
insert into public.refine_album (name, note) values
  ('Places to go', 'Bars, restaurants, shops, galleries and spots to visit, from any app')
on conflict (name) do nothing;
alter table public.refine_album enable row level security;
revoke all on public.refine_album from anon, authenticated;

create or replace function public.refine_bins()
returns jsonb language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'albums', (select jsonb_agg(jsonb_build_object('name', name, 'n', n) order by n desc, name)
               from (select f.name, coalesce(c.n, 0) n
                     from (select folder as name from inbox where source <> 'instagram_selfchat' and not refine_catchall(folder)
                           union select name from refine_album) f
                     left join (select folder, count(*) n from inbox where source <> 'instagram_selfchat' group by folder) c on c.folder = f.name) a),
    'feelings', (select jsonb_agg(jsonb_build_object('id', f.id, 'name', f.label, 'note', f.note,
                   'n', (select count(*) from refinement r where r.target_type = 'feeling' and r.target = f.id::text)) order by f.id)
                 from refine_feeling f),
    'projects', (select jsonb_agg(jsonb_build_object('id', id, 'name', title, 'kind', kind,
                   'n', (select count(*) from refinement r where r.target_type = 'project' and r.target = node.id::text))
                   order by (kind = 'venture') desc, (kind = 'project') desc, id desc)
                 from node where kind in ('project', 'venture')),
    'done', (select count(distinct inbox_id) from refinement),
    'today', (select count(distinct inbox_id) from refinement where created_at > now() - interval '18 hours')
  )
$$;

-- Suggestions for one save. Uses the save's own embedding, plus (optionally) the
-- embedding of what Toni typed or said, passed in as text '[...]'.
--  albums:   folders of its nearest filed neighbours, weighted by similarity
--  projects: project/venture nodes closest in meaning
--  feelings: feelings Toni gave to the nearest saves he has already refined
create or replace function public.refine_suggest(p_inbox uuid, p_note_vec text default null)
returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare
  v vector(768);
  item vector(768);
  me bigint;
begin
  select n.id, n.embedding into me, item
  from node n where n.source_table = 'inbox' and n.source_id = p_inbox::text;

  if p_note_vec is not null and item is not null then v := item + p_note_vec::vector(768);
  elsif p_note_vec is not null then v := p_note_vec::vector(768);
  else v := item;
  end if;
  if v is null then return jsonb_build_object('albums', '[]'::jsonb, 'projects', '[]'::jsonb, 'feelings', '[]'::jsonb); end if;

  perform set_config('hnsw.ef_search', '200', true);
  return (
    with near as (
      select n.id, 1 - (n.embedding <=> v) as sim
      from node n
      where n.embedding is not null and n.id is distinct from me
      order by n.embedding <=> v
      limit 120
    ),
    filed as (
      select i.folder, near.sim, near.id
      from near join node n on n.id = near.id and n.source_table = 'inbox'
      join inbox i on i.id::text = n.source_id
      where i.source <> 'instagram_selfchat' and not refine_catchall(i.folder)
    ),
    alb as (
      select folder as name, round(sum(sim)::numeric, 2) as score, count(*) as hits
      from filed group by folder order by sum(sim) desc limit 4
    ),
    prj as (
      select p.id, p.title as name, p.kind, round((1 - (p.embedding <=> v))::numeric, 3) as score
      from node p where p.kind in ('project', 'venture') and p.embedding is not null
      order by p.embedding <=> v limit 3
    ),
    fel as (
      select f.id, f.label as name, round(sum(near.sim)::numeric, 2) as score
      from near join refinement r on r.node_id = near.id and r.target_type = 'feeling'
      join refine_feeling f on f.id::text = r.target
      group by f.id, f.label order by sum(near.sim) desc limit 2
    )
    select jsonb_build_object(
      'albums', coalesce((select jsonb_agg(to_jsonb(alb)) from alb), '[]'::jsonb),
      'projects', coalesce((select jsonb_agg(to_jsonb(prj)) from prj), '[]'::jsonb),
      'feelings', coalesce((select jsonb_agg(to_jsonb(fel)) from fel), '[]'::jsonb)
    )
  );
end $$;

revoke all on function public.refine_suggest(uuid, text), public.refine_bins() from public, anon, authenticated;
grant execute on function public.refine_suggest(uuid, text), public.refine_bins() to service_role;

-- Fresh copies of specific saves (restoring where Toni was), skipping any already refined.
create or replace function public.refine_items(p_ids uuid[])
returns jsonb language sql stable security definer set search_path = public as $$
  with picked as (
    select i.id as inbox_id, i.source, i.folder, i.url, i.title, i.full_text, i.author_handle,
           i.media_urls[1] as media_url, i.video_route, i.created_at,
           n.id as node_id, n.image_caption, c.image_key,
           n.tagged_at, n.tagged_model, (n.embedded_at is not null) as embedded,
           array_position(p_ids, i.id) as pos
    from inbox i
    left join node n on n.source_table = 'inbox' and n.source_id = i.id::text
    left join bot_node_card c on c.node_id = n.id
    where i.id = any(p_ids) and i.source <> 'instagram_selfchat'
      and not exists (select 1 from refinement r where r.inbox_id = i.id)
  )
  select coalesce(jsonb_agg(to_jsonb(p) - 'pos' || jsonb_build_object(
      'doors', coalesce((select jsonb_agg(d.label order by d.label) from node_door nd join door d on d.id = nd.door_id
                         where nd.node_id = p.node_id and nd.door_id <> 'cross_door'), '[]'::jsonb),
      'concepts', coalesce((select jsonb_agg(c.label order by nc.confidence desc nulls last) from node_concept nc join concept c on c.id = nc.concept_id
                            where nc.node_id = p.node_id), '[]'::jsonb),
      'tags', coalesce((select jsonb_agg(t.label) from (select t.label from node_tag nt join tag t on t.id = nt.tag_id
                        where nt.node_id = p.node_id and t.slug not like 'folder-%' order by nt.confidence desc nulls last limit 8) t), '[]'::jsonb)
    ) order by p.pos), '[]'::jsonb)
  from picked p
$$;
revoke all on function public.refine_items(uuid[]) from public, anon, authenticated;
grant execute on function public.refine_items(uuid[]) to service_role;
