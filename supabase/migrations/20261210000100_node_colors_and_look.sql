-- Colour measurement (same method as tonidex.html measure()) and a design-eye "look" description per image node.
alter table public.node
  add column if not exists colors jsonb,          -- {s: share per bucket, d: dominant bucket, p: [hex x4], h: mean hue or -1, l: mean lightness}
  add column if not exists look text,             -- palette, texture, type, layout, medium, mood
  add column if not exists look_source text,      -- model that wrote it
  add column if not exists look_at timestamptz;
create index if not exists node_colors_dominant_idx on public.node ((colors->>'d')) where colors is not null;
