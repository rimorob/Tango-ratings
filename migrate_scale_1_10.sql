-- Scores run from 1 to 10. Run once in the Supabase SQL Editor (safe to run again).
-- NOT VALID: new and changed rows are checked; old test rows are left alone.
begin;

do $$
declare c record;
begin
  -- drop whatever currently limits the three score columns, whatever it is called
  for c in
    select conname from pg_constraint
    where conrelid = 'public.scores_v2'::regclass and contype = 'c'
      and pg_get_constraintdef(oid) ~ '(musicality|technique|teamwork)'
  loop
    execute format('alter table public.scores_v2 drop constraint %I', c.conname);
  end loop;
end $$;

alter table public.scores_v2
  add constraint scores_v2_musicality_check check (musicality between 1 and 10) not valid,
  add constraint scores_v2_technique_check  check (technique  between 1 and 10) not valid,
  add constraint scores_v2_teamwork_check   check (teamwork   between 1 and 10) not valid;

commit;

-- Should list three constraints, each saying 1 to 10:
select conname, pg_get_constraintdef(oid) from pg_constraint
where conrelid = 'public.scores_v2'::regclass and contype = 'c'
  and pg_get_constraintdef(oid) ~ '(musicality|technique|teamwork)';
