-- Retain v1: spaced-repetition quiz cards from saved items, delivered by the Toni Daily bot
-- (edge function telegram-daily). Brief: social_ingest/retain_and_daily_picks_brief_2026-11-18.md
--
-- Service role only: RLS is on with no policies, so the anon/authenticated keys can't read or write.

-- Items to quiz on beyond the Ai/learning folder (set later by the capture bot's 🧠 Retain button).
alter table public.inbox add column if not exists retain boolean not null default false;

create table if not exists public.retain_card (
  id              bigserial primary key,
  inbox_id        uuid not null references public.inbox(id) on delete cascade,
  node_id         bigint references public.node(id) on delete set null,
  kind            text not null check (kind in ('mcq', 'recall')),
  question        text not null,
  answer          text not null,
  options         jsonb,            -- mcq only: array of 3-4 strings
  correct_index   int,              -- mcq only: index into options
  source_quote    text,             -- the line in the transcript/notes the card is built on
  fsrs            jsonb,            -- ts-fsrs Card state; null = never reviewed
  due_at          timestamptz not null default now(),
  reps            int not null default 0,
  lapses          int not null default 0,
  last_grade      int,              -- 1 again, 2 hard, 3 good, 4 easy
  last_reviewed_at timestamptz,
  pending_msg_id  bigint,           -- Telegram message id of an unanswered ask (recall waits for a reply)
  suspended       boolean not null default false,
  model           text,
  created_at      timestamptz not null default now(),
  constraint retain_card_mcq_shape check (
    kind = 'recall' or (jsonb_typeof(options) = 'array' and correct_index is not null)
  )
);
create index if not exists retain_card_due_idx on public.retain_card (due_at) where not suspended;
create index if not exists retain_card_inbox_idx on public.retain_card (inbox_id);
create index if not exists retain_card_pending_idx on public.retain_card (pending_msg_id) where pending_msg_id is not null;

create table if not exists public.retain_review (
  id           bigserial primary key,
  card_id      bigint not null references public.retain_card(id) on delete cascade,
  answered_at  timestamptz not null default now(),
  answer_text  text,
  grade        int not null check (grade between 1 and 4),
  feedback     text,
  latency_s    int
);
create index if not exists retain_review_card_idx on public.retain_review (card_id, answered_at desc);

-- One row per evening send, so the 18:00 and 19:00 UTC cron ticks can't double-send.
create table if not exists public.daily_send_log (
  day      date primary key,
  sent_at  timestamptz not null default now(),
  cards    int not null default 0
);

alter table public.retain_card   enable row level security;
alter table public.retain_review enable row level security;
alter table public.daily_send_log enable row level security;

-- Shared secret for the cron-only routes (/send, /setup) of telegram-daily. Generated in the
-- database and kept in Vault so it never exists on disk; pg_cron reads it for the header and the
-- function checks it through this function.
do $$
begin
  if not exists (select 1 from vault.secrets where name = 'daily_cron_secret') then
    perform vault.create_secret(encode(extensions.gen_random_bytes(32), 'hex'), 'daily_cron_secret',
                                'auth header for telegram-daily /send and /setup');
  end if;
end $$;

create or replace function public.daily_cron_secret_ok(p_secret text)
returns boolean
language sql
security definer
set search_path = ''
as $$
  select exists (
    select 1 from vault.decrypted_secrets
    where name = 'daily_cron_secret' and decrypted_secret = p_secret and length(p_secret) >= 32
  );
$$;
revoke all on function public.daily_cron_secret_ok(text) from public, anon, authenticated;
grant execute on function public.daily_cron_secret_ok(text) to service_role;
