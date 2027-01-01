-- Category winners and error bars on the projector. Safe to run more than once.
alter table public.rankings add column if not exists details jsonb;
notify pgrst, 'reload schema';
