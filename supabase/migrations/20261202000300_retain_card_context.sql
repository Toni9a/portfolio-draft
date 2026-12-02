-- Short "what this video is about" line, shown above each Retain question so it can be placed.
alter table public.retain_card add column if not exists context text;
