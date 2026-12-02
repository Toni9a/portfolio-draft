-- Evening send for the Toni Daily bot. Runs at 18:00 and 19:00 UTC; telegram-daily only sends when
-- it's 19:xx in Europe/London (so it follows BST/GMT) and daily_send_log stops a second send.
create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

select cron.unschedule(jobid) from cron.job where jobname = 'telegram-daily-send';

select cron.schedule(
  'telegram-daily-send',
  '0 18,19 * * *',
  $job$
  select net.http_post(
    url := 'https://dmlwcrbjetpgqacblvqp.supabase.co/functions/v1/telegram-daily/send',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'x-cron-secret', (select decrypted_secret from vault.decrypted_secrets where name = 'daily_cron_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
  $job$
);
