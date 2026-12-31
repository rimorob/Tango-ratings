-- schema_v7: crazy-QC hardening. Run in Supabase SQL editor.
-- Safe to run once; constraints use IF NOT EXISTS where Postgres allows.

-- dances / round ranges
alter table competitions drop constraint if exists competitions_dances_range;
alter table competitions add constraint competitions_dances_range
  check (dances between 1 and 30);
alter table competitions drop constraint if exists competitions_round_range;
alter table competitions add constraint competitions_round_range
  check (current_round between 0 and dances);

-- one void per score
create unique index if not exists voids_score_id_unique on voids(score_id);

-- publish batches: one batch_uuid per publish, unique per dancer in batch
alter table rankings add column if not exists batch_uuid text;
create unique index if not exists rankings_batch_unique
  on rankings(competition_id, batch_uuid, role, number)
  where batch_uuid is not null;

-- Row-level security hardening (enabled, not optional):
-- 1. Anonymous score inserts only for the currently open round, with a
--    scorer and partner who exist in that competition, opposite roles.
--    (Policy name from schema_v2 is "anon write".)
drop policy if exists "anon write" on public.scores_v2;
drop policy if exists "anon insert scores" on public.scores_v2;
create policy "anon insert scores" on public.scores_v2 for insert to anon
  with check (
    exists (select 1 from public.competitions c
            where c.id = scores_v2.competition_id and c.round_open
              and c.current_round = scores_v2.round)
    and exists (select 1 from public.competitors s
                join public.competitors p
                  on p.competition_id = s.competition_id
                 and p.role <> s.role and p.number = scores_v2.partner_number
                 and p.active
                where s.id = scores_v2.scorer_id
                  and s.competition_id = scores_v2.competition_id
                  and s.active));
-- Operator manual entry uses the authenticated role ("operator insert"
-- from schema_v4) and is unaffected.

-- 2. Scores stay sealed: anonymous reads of scores/voids removed.
--    Dancer pages never read scores_v2; projector reads competitions
--    and published rankings only.
drop policy if exists "anon read" on public.scores_v2;
drop policy if exists "anon read" on public.voids;
revoke select on public.scores_v2 from anon;
revoke select on public.voids from anon;

-- 3. Legacy v1 submissions table dropped (superseded by scores_v2;
--    schema.sql retired from the repo).
drop table if exists public.submissions;
