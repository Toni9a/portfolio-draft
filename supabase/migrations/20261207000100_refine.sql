-- Refine (2026-12-07): an MDR-style sorting screen for saves.
-- Toni is shown one save at a time and drops it into albums (inbox.folder),
-- feelings (refine_feeling) or projects (work nodes), optionally talking a
-- voice note over it. Every choice is kept in `refinement`; the note and
-- labels are folded into the node's embedding text by embed_nodes.py --refined.
-- Service role only, like the other Tonidex tables.

create table if not exists public.refine_feeling (
  id bigint generated always as identity primary key,
  label text not null unique,
  note text,
  created_at timestamptz not null default now()
);

insert into public.refine_feeling (label, note) values
  ('Want to make this', 'I want to build or make something like it'),
  ('Steal the look', 'The visual style is the point'),
  ('Makes me laugh', 'Funny, keep it for the feeling'),
  ('Uneasy', 'Unsettling or makes me think twice')
on conflict (label) do nothing;

create table if not exists public.refinement (
  id bigint generated always as identity primary key,
  session_id uuid,
  inbox_id uuid not null references public.inbox(id) on delete cascade,
  node_id bigint references public.node(id) on delete set null,
  target_type text not null check (target_type in ('album', 'feeling', 'project', 'skip', 'note')),
  target text,          -- folder name, refine_feeling.id or project node id
  target_label text,
  transcript text,      -- what Toni said while looking at it
  audio_path text,      -- storage object in bucket refine-audio
  prev_folder text,     -- for undo
  prev_route text,      -- for undo
  applied_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists refinement_inbox_idx on public.refinement (inbox_id);
create index if not exists refinement_node_idx on public.refinement (node_id);

alter table public.refine_feeling enable row level security;
alter table public.refinement enable row level security;
revoke all on public.refine_feeling, public.refinement from anon, authenticated;

insert into storage.buckets (id, name, public)
values ('refine-audio', 'refine-audio', false)
on conflict (id) do nothing;

-- Folders that mean "not really sorted yet".
create or replace function public.refine_catchall(f text) returns boolean
language sql immutable as $$
  select f is null or f in ('TikTok saves', 'Instagram saves', 'Instagram see more', 'Skip')
$$;

-- The next things to refine. p_pile: 'unfiled' (catch-all folders, in the graph),
-- 'dropped' (TikToks the caption check threw out, never in the graph), 'all'.
-- Never returns the Instagram self-chat, or anything already refined.
create or replace function public.refine_queue(p_pile text default 'unfiled', p_limit int default 12)
returns jsonb language sql stable security definer set search_path = public as $$
  with cand as (
    select i.id as inbox_id, i.source, i.folder, i.url, i.title, i.full_text, i.author_handle,
           i.media_urls[1] as media_url, i.video_route, i.created_at,
           n.id as node_id, n.image_caption, c.image_key
    from inbox i
    left join node n on n.source_table = 'inbox' and n.source_id = i.id::text
    left join bot_node_card c on c.node_id = n.id
    where i.source <> 'instagram_selfchat'
      and coalesce(i.video_route, '') <> 'unavailable'
      and not exists (select 1 from refinement r where r.inbox_id = i.id)
      and case p_pile
            when 'dropped' then i.video_route = 'triaged_out'
            when 'unfiled' then refine_catchall(i.folder) and coalesce(i.video_route, '') <> 'triaged_out'
            else true
          end
  )
  select jsonb_build_object(
    'left', (select count(*) from cand),
    'items', coalesce((select jsonb_agg(to_jsonb(x)) from (select * from cand order by random() limit greatest(1, least(p_limit, 50))) x), '[]'::jsonb)
  )
$$;

-- Lists to sort into, plus progress.
create or replace function public.refine_bins()
returns jsonb language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'albums', (select jsonb_agg(jsonb_build_object('name', folder, 'n', n) order by n desc)
               from (select folder, count(*) n from inbox
                     where source <> 'instagram_selfchat' and not refine_catchall(folder)
                     group by folder) f),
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

-- Fold refinements into the graph. Safe to re-run.
--  album   -> moves the save out of a catch-all folder into that album
--  project -> edge save -> project (rel 'refined_into')
--  any choice on a dropped TikTok -> back to 'pending' so the video pass picks it up
-- Called by the edge function after each save, and fills node_id once a
-- dropped TikTok has been synced into the graph later.
create or replace function public.refine_apply()
returns int language plpgsql security definer set search_path = public as $$
declare k int := 0;
begin
  update refinement r set node_id = n.id
  from node n where r.node_id is null and n.source_table = 'inbox' and n.source_id = r.inbox_id::text;

  insert into edge (from_node, to_node, rel, weight, origin)
  select r.node_id, p.id, 'refined_into', 1, 'refine'
  from refinement r join node p on p.id::text = r.target
  where r.target_type = 'project' and r.node_id is not null
  on conflict (from_node, to_node, rel) do nothing;

  update refinement set applied_at = now()
  where applied_at is null and (target_type <> 'project' or node_id is not null);
  get diagnostics k = row_count;
  return k;
end $$;

revoke all on function public.refine_queue(text, int), public.refine_bins(), public.refine_apply(), public.refine_catchall(text)
  from public, anon, authenticated;
grant execute on function public.refine_queue(text, int), public.refine_bins(), public.refine_apply(), public.refine_catchall(text)
  to service_role;

-- 2026-12-07 later: the queue also returns what the pipeline already decided
-- (tagged_at, tagged_model, embedded, doors, concepts, tags) for the "machine read" box.
create or replace function public.refine_queue(p_pile text default 'unfiled', p_limit int default 12)
returns jsonb language sql stable security definer set search_path = public as $$
  with cand as (
    select i.id as inbox_id, i.source, i.folder, i.url, i.title, i.full_text, i.author_handle,
           i.media_urls[1] as media_url, i.video_route, i.created_at,
           n.id as node_id, n.image_caption, c.image_key,
           n.tagged_at, n.tagged_model, (n.embedded_at is not null) as embedded
    from inbox i
    left join node n on n.source_table = 'inbox' and n.source_id = i.id::text
    left join bot_node_card c on c.node_id = n.id
    where i.source <> 'instagram_selfchat'
      and coalesce(i.video_route, '') <> 'unavailable'
      and not exists (select 1 from refinement r where r.inbox_id = i.id)
      and case p_pile
            when 'dropped' then i.video_route = 'triaged_out'
            when 'unfiled' then refine_catchall(i.folder) and coalesce(i.video_route, '') <> 'triaged_out'
            else true
          end
  ),
  picked as (select * from cand order by random() limit greatest(1, least(p_limit, 50)))
  select jsonb_build_object(
    'left', (select count(*) from cand),
    'items', coalesce((select jsonb_agg(to_jsonb(p) || jsonb_build_object(
        'doors', coalesce((select jsonb_agg(d.label order by d.label) from node_door nd join door d on d.id = nd.door_id
                           where nd.node_id = p.node_id and nd.door_id <> 'cross_door'), '[]'::jsonb),
        'concepts', coalesce((select jsonb_agg(c.label order by nc.confidence desc nulls last) from node_concept nc join concept c on c.id = nc.concept_id
                              where nc.node_id = p.node_id), '[]'::jsonb),
        'tags', coalesce((select jsonb_agg(t.label) from (select t.label from node_tag nt join tag t on t.id = nt.tag_id
                          where nt.node_id = p.node_id and t.slug not like 'folder-%' order by nt.confidence desc nulls last limit 8) t), '[]'::jsonb)
      )) from picked p), '[]'::jsonb)
  )
$$;
revoke all on function public.refine_queue(text, int) from public, anon, authenticated;
grant execute on function public.refine_queue(text, int) to service_role;
