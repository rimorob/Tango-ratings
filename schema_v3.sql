-- Tango Ratings v3: correction path. Run once in Supabase SQL Editor.
-- Voiding marks the row voided (original values preserved, audit row
-- in public.voids) and frees the (competition, round, scorer) slot
-- so a corrected score can be submitted.

alter table public.scores_v2 add column if not exists voided boolean not null default false;

alter table public.scores_v2 drop constraint if exists scores_v2_competition_id_round_scorer_id_key;

create unique index if not exists scores_v2_one_live_per_round
  on public.scores_v2 (competition_id, round, scorer_id)
  where not voided;

create policy "anon void" on public.scores_v2 for update to anon using (true) with check (true);
grant update (voided) on public.scores_v2 to anon;

-- Phase-driven workflow state.
alter table public.competitions add column if not exists phase text not null default 'setup';
alter table public.competitions add column if not exists published_at timestamptz;
alter table public.competitions add column if not exists round_started_at timestamptz;
