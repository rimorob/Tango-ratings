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

-- NOTE (review before enabling): restrict anonymous score inserts to the
-- currently open round. This changes the scores_v2 insert policy; test
-- with a real credential card after running. Manual operator entry uses
-- the authenticated operator role and is unaffected if its policy is separate.
-- drop policy if exists "anon insert scores" on scores_v2;
-- create policy "anon insert scores" on scores_v2 for insert to anon
--   with check (exists (
--     select 1 from competitions c
--     where c.id = competition_id and c.round_open and c.current_round = round));
