-- Remove the limits on how many dancers can sign up and on dancer numbers.
-- Run once in the Supabase SQL editor. Safe to run again.

-- Dancer numbers: any positive number, instead of 1 to 99.
do $$
declare r record;
begin
  for r in
    select con.conname, con.conrelid::regclass as tbl
      from pg_constraint con
      join pg_attribute a on a.attrelid = con.conrelid and a.attnum = any (con.conkey)
     where con.contype = 'c'
       and ((con.conrelid = 'public.competitors'::regclass and a.attname = 'number')
         or (con.conrelid = 'public.scores_v2'::regclass and a.attname = 'partner_number'))
  loop
    execute format('alter table %s drop constraint %I', r.tbl, r.conname);
  end loop;
  alter table public.competitors
    add constraint competitors_number_check check (number > 0);
  alter table public.scores_v2
    add constraint scores_v2_partner_number_check check (partner_number > 0);
end $$;

-- Sign-up: no cap per role.
create or replace function public.register_dancer(
  p_competition bigint,
  p_role text,
  p_name text,
  p_token_hash text
)
returns table (role text, number int)
language plpgsql
security definer
set search_path = public
as $$
declare
  v_phase text;
  v_number int;
begin
  if p_role not in ('leader', 'follower') then
    raise exception 'invalid role';
  end if;
  if p_token_hash is null or p_token_hash !~ '^[0-9a-f]{64}$' then
    raise exception 'invalid token';
  end if;
  if p_name is null or length(btrim(p_name)) < 3 or length(p_name) > 90 then
    raise exception 'invalid name';
  end if;

  -- Lock the competition row: serializes registrations so two phones
  -- cannot take the same number.
  select c.phase into v_phase
    from public.competitions c
   where c.id = p_competition
     for update;
  if not found then
    raise exception 'competition not found';
  end if;
  if v_phase not in ('setup', 'checkin') then
    raise exception 'registration closed';
  end if;

  select coalesce(max(cp.number), 0) + 1 into v_number
    from public.competitors cp
   where cp.competition_id = p_competition
     and cp.role = p_role;
  insert into public.competitors
    (competition_id, role, number, name, token_hash,
     active, checked_in, registration)
  values
    (p_competition, p_role, v_number,
     nullif(btrim(coalesce(p_name, '')), ''), p_token_hash,
     true, true, 'phone');

  return query select p_role, v_number;
end;
$$;

revoke all on function public.register_dancer(bigint, text, text, text)
  from public;
grant execute on function public.register_dancer(bigint, text, text, text)
  to anon, authenticated;
