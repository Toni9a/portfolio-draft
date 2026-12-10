-- Named visual style families (recurring looks Toni saves) and which saves belong to them. 2026-12-10.
create table if not exists public.style_family (
  id bigserial primary key,
  slug text unique not null,
  label text not null,
  description text,
  created_at timestamptz not null default now()
);
create table if not exists public.node_style_family (
  node_id bigint not null references public.node(id) on delete cascade,
  family_id bigint not null references public.style_family(id) on delete cascade,
  origin text,
  primary key (node_id, family_id)
);
create index if not exists node_style_family_family_idx on public.node_style_family (family_id);
alter table public.style_family enable row level security;
alter table public.node_style_family enable row level security;
-- No policies: service role only (Tonidex MCP, tonidex-map), like the rest of the private graph.
