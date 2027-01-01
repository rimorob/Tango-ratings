-- Dancers can change a score while the round is open; the operator score sheet can
-- correct one in a single step. Old rows are only marked void, never deleted.
-- Run once in the Supabase SQL Editor (safe to run again).
begin;

-- Dancer: proves who they are with the token their phone holds.
create or replace function public.dancer_score(
  p_competition bigint, p_round int, p_token text, p_partner int,
  p_musicality numeric, p_technique numeric, p_teamwork numeric, p_client_uuid text)
returns text language plpgsql security definer set search_path = public as $$
declare me public.competitors%rowtype; comp public.competitions%rowtype;
begin
  select * into me from competitors
   where competition_id = p_competition and active
     and token_hash = encode(sha256(convert_to(p_token, 'UTF8')), 'hex');
  if not found then raise exception 'unknown dancer'; end if;

  select * into comp from competitions where id = p_competition for share;
  if not (comp.round_open and comp.phase = 'live' and comp.current_round = p_round) then
    raise exception 'scoring closed';
  end if;

  perform pg_advisory_xact_lock(p_competition::int, me.id::int);
  -- a retry of something already saved changes nothing
  if exists (select 1 from scores_v2 where client_uuid = p_client_uuid) then return 'ok'; end if;

  if not exists (select 1 from competitors where competition_id = p_competition
                  and role <> me.role and number = p_partner and active) then
    raise exception 'no such partner';
  end if;
  if exists (select 1 from jsonb_array_elements(coalesce(comp.pairings -> (p_round::text) -> 'bye', '[]'::jsonb)) b
              where (b ->> (case when me.role = 'leader' then 0 else 1 end))::int = me.number) then
    raise exception 'bye this round';
  end if;

  update scores_v2 set voided = true
   where competition_id = p_competition and round = p_round and scorer_id = me.id and not voided;
  insert into scores_v2 (competition_id, round, scorer_id, partner_number, musicality, technique, teamwork, client_uuid)
  values (p_competition, p_round, me.id, p_partner, p_musicality, p_technique, p_teamwork, p_client_uuid);
  return 'ok';
end $$;

-- Operator: p_expected is the score id on screen (null if none), so that two people
-- cannot silently overwrite each other. Null scores mean "remove".
create or replace function public.operator_score(
  p_competition bigint, p_round int, p_scorer bigint, p_expected bigint,
  p_partner int, p_musicality numeric, p_technique numeric, p_teamwork numeric)
returns text language plpgsql security invoker set search_path = public as $$
declare current_id bigint;
begin
  perform pg_advisory_xact_lock(p_competition::int, p_scorer::int);
  select id into current_id from scores_v2
   where competition_id = p_competition and round = p_round and scorer_id = p_scorer and not voided;
  if current_id is distinct from p_expected then raise exception 'changed meanwhile'; end if;
  if current_id is not null then
    update scores_v2 set voided = true where id = current_id;
    insert into voids (score_id, reason) values (current_id, 'operator correction') on conflict do nothing;
  end if;
  if p_musicality is not null then
    insert into scores_v2 (competition_id, round, scorer_id, partner_number, musicality, technique, teamwork, client_uuid)
    values (p_competition, p_round, p_scorer, p_partner, p_musicality, p_technique, p_teamwork, 'manual-' || gen_random_uuid());
  end if;
  return 'ok';
end $$;

revoke all on function public.dancer_score(bigint,int,text,int,numeric,numeric,numeric,text) from public;
revoke all on function public.operator_score(bigint,int,bigint,bigint,int,numeric,numeric,numeric) from public, anon;
grant execute on function public.dancer_score(bigint,int,text,int,numeric,numeric,numeric,text) to anon, authenticated;
grant execute on function public.operator_score(bigint,int,bigint,bigint,int,numeric,numeric,numeric) to authenticated;

-- Self-test on throwaway rows, which are rolled back. Any failure stops the whole script.
do $$
declare c bigint; l bigint; live int; total int; m numeric;
begin
  begin
    insert into competitions (name, dances, current_round, round_open, phase)
    values ('self-test', 1, 1, true, 'live') returning id into c;
    insert into competitors (competition_id, role, number, name, token_hash)
    values (c, 'leader', 1, 't', encode(sha256(convert_to('self-test-token', 'UTF8')), 'hex')) returning id into l;
    insert into competitors (competition_id, role, number, name, token_hash) values (c, 'follower', 1, 't', 'x');
    perform dancer_score(c, 1, 'self-test-token', 1, 5, 5, 5, 'self-test-a');
    perform dancer_score(c, 1, 'self-test-token', 1, 8, 8, 8, 'self-test-b');
    perform dancer_score(c, 1, 'self-test-token', 1, 5, 5, 5, 'self-test-a');  -- late retry
    select count(*) filter (where not voided), count(*), max(musicality) filter (where not voided)
      into live, total, m from scores_v2 where competition_id = c;
    if not (live = 1 and total = 2 and m = 8) then raise exception 'dancer_score self-test failed'; end if;
    perform operator_score(c, 1, l, (select id from scores_v2 where competition_id = c and not voided), 1, 9, 9, 9);
    select max(musicality) filter (where not voided) into m from scores_v2 where competition_id = c;
    if m is distinct from 9 then raise exception 'operator_score self-test failed'; end if;
    raise exception 'SELFTEST_OK';
  exception when others then
    if sqlerrm <> 'SELFTEST_OK' then raise; end if;
  end;
end $$;

notify pgrst, 'reload schema';
commit;

select 'installed, self-test passed' as result;
