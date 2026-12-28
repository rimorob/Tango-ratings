-- Tango Ratings v5: rename scoring axes to Musicality / Technique / Teamwork.
-- Run ONCE in Supabase SQL Editor, near-simultaneously with pushing the
-- updated app code: scoring breaks between the code push and this query
-- (old code writes movement/connection, new code writes technique/teamwork).
-- Test data only at rename time, so the brief break is acceptable.
-- Idempotent-ish: each rename is skipped if already applied.

do $$
begin
  if exists (select 1 from information_schema.columns
             where table_schema='public' and table_name='scores_v2' and column_name='movement') then
    alter table public.scores_v2 rename column movement to technique;
  end if;
  if exists (select 1 from information_schema.columns
             where table_schema='public' and table_name='scores_v2' and column_name='connection') then
    alter table public.scores_v2 rename column connection to teamwork;
  end if;
  if exists (select 1 from information_schema.columns
             where table_schema='public' and table_name='submissions' and column_name='movement') then
    alter table public.submissions rename column movement to technique;
  end if;
  if exists (select 1 from information_schema.columns
             where table_schema='public' and table_name='submissions' and column_name='connection') then
    alter table public.submissions rename column connection to teamwork;
  end if;
end $$;
