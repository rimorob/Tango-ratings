-- schema_v8: QR self-registration. Run in Supabase SQL editor.
-- Dancers scan the projector registration QR, tap Leader/Follower, and
-- get the next number in that role with a token generated on their
-- phone (only its SHA-256 hash reaches the database). Operator
-- bulk-add / credential cards and paper walk-ons keep working; the
-- registration column records which route each dancer came in by.
-- Safe to re-run: column/function use IF NOT EXISTS / OR REPLACE.

alter table public.competitors
  add column if not exists registration text not null default 'operator';
alter table public.competitors
  drop constraint if exists competitors_registration_check;
alter table public.competitors
  add constraint competitors_registration_check
  check (registration in ('operator', 'phone', 'paper'));

-- The only anonymous path that creates a competitor. Direct anon
-- insert on competitors stays revoked (operator-only, schema_v4);
-- this function runs as its owner and validates everything itself.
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
  v_active int;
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

  select count(*) into v_active
    from public.competitors cp
   where cp.competition_id = p_competition
     and cp.role = p_role
     and cp.active;
  if v_active >= 50 then
    raise exception 'registration full for this role';
  end if;

  select coalesce(max(cp.number), 0) + 1 into v_number
    from public.competitors cp
   where cp.competition_id = p_competition
     and cp.role = p_role;
  if v_number > 99 then
    raise exception 'registration full for this role';
  end if;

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
