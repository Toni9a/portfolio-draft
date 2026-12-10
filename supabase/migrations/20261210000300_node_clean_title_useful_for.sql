-- Readable title and a one-line "useful for" per save (Claude backfill 2026-12-10). Original title is untouched.
alter table public.node
  add column if not exists clean_title text,
  add column if not exists useful_for text,
  add column if not exists frames_at timestamptz;   -- when video frames were described (look from frames)
