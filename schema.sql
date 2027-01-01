-- Tango Ratings schema — final state. Run once in the Supabase SQL
-- Editor on a fresh project. (Version history lives in git; this file
-- replaces the old schema_v2..v8 migration sequence.)
--
-- BEFORE running: Dashboard -> Authentication -> Users -> Add user
-- (operator email + a password you choose; tick auto-confirm).
-- Operator writes require that authenticated login. Dancers stay
-- anonymous: register via QR, insert scores in the open round, check
-- in, read competitions/competitors/published rankings. Scores are
-- sealed: no anonymous read of scores or voids. Raw scores are
-- append-only; corrections void the original (values preserved, audit
-- row in public.voids) and free the (competition, round, scorer) slot.

-- ---------------------------------------------------------------- tables

create table if not exists public.competitions (
  id bigint generated always as identity primary key,
  name text not null,
  dances int not null default 9
    constraint competitions_dances_range check (dances between 1 and 30),
  current_round int not null default 0,
  round_open boolean not null default false,
  archived boolean not null default false,
  phase text not null default 'setup',
  published_at timestamptz,
  round_started_at timestamptz,
  pairings jsonb,
  created_at timestamptz not null default now(),
  constraint competitions_round_range
    check (current_round between 0 and dances)
);

create table if not exists public.competitors (
  id bigint generated always as identity primary key,
  competition_id bigint not null references public.competitions(id),
  role text not null check (role in ('leader', 'follower')),
  number int not null check (number between 1 and 99),
  name text,
  token_hash text not null,
  active boolean not null default true,
  checked_in boolean not null default false,
  registration text not null default 'operator'
    constraint competitors_registration_check
    check (registration in ('operator', 'phone', 'paper')),
  created_at timestamptz not null default now(),
  unique (competition_id, role, number)
);

create table if not exists public.scores_v2 (
  id bigint generated always as identity primary key,
  competition_id bigint not null references public.competitions(id),
  round int not null check (round >= 1),
  scorer_id bigint not null references public.competitors(id),
  partner_number int not null check (partner_number between 1 and 99),
  musicality numeric not null check (musicality between 1 and 10),
  technique numeric not null check (technique between 1 and 10),
  teamwork numeric not null check (teamwork between 1 and 10),
  client_uuid text unique,
  voided boolean not null default false,
  created_at timestamptz not null default now()
);

-- One live score per (competition, round, scorer); voiding frees the slot.
create unique index if not exists scores_v2_one_live_per_round
  on public.scores_v2 (competition_id, round, scorer_id)
  where not voided;

create table if not exists public.voids (
  id bigint generated always as identity primary key,
  score_id bigint not null references public.scores_v2(id),
  reason text,
  created_at timestamptz not null default now()
);

-- One void per score.
create unique index if not exists voids_score_id_unique
  on public.voids (score_id);

create table if not exists public.rankings (
  id bigint generated always as identity primary key,
  competition_id bigint not null references public.competitions(id),
  role text not null check (role in ('leader', 'follower')),
  number int not null,
  score numeric not null,
  scores_received int not null,
  batch_uuid text,
  published_at timestamptz not null default now()
);
alter table public.rankings add column if not exists details jsonb;

-- One batch_uuid per publish, unique per dancer in the batch.
create unique index if not exists rankings_batch_unique
  on public.rankings (competition_id, batch_uuid, role, number)
  where batch_uuid is not null;

-- ------------------------------------------------------- row-level security

alter table public.competitions enable row level security;
alter table public.competitors enable row level security;
alter table public.scores_v2 enable row level security;
alter table public.voids enable row level security;
alter table public.rankings enable row level security;

-- competitions: anon read only; operator writes.
drop policy if exists "anon read" on public.competitions;
create policy "anon read" on public.competitions
  for select to anon using (true);
drop policy if exists "operator all" on public.competitions;
create policy "operator all" on public.competitions
  for all to authenticated using (true) with check (true);

-- competitors: anon read + check-in column update only; operator writes.
-- (Anonymous creation happens only through register_dancer below.)
drop policy if exists "anon read" on public.competitors;
create policy "anon read" on public.competitors
  for select to anon using (true);
drop policy if exists "anon update" on public.competitors;
create policy "anon update" on public.competitors
  for update to anon using (true) with check (true);
drop policy if exists "operator all" on public.competitors;
create policy "operator all" on public.competitors
  for all to authenticated using (true) with check (true);

-- scores_v2: anon insert only for the currently open round, with a
-- scorer and partner who exist in that competition, opposite roles,
-- both active. No anon read (scores sealed). Operator reads, inserts
-- (manual paper entry), and voids; originals are never deleted.
drop policy if exists "anon insert scores" on public.scores_v2;
create policy "anon insert scores" on public.scores_v2
  for insert to anon
  with check (
    exists (select 1 from public.competitions c
            where c.id = scores_v2.competition_id and c.round_open
              and c.current_round = scores_v2.round)
    and exists (select 1 from public.competitors s
                join public.competitors p
                  on p.competition_id = s.competition_id
                 and p.role <> s.role
                 and p.number = scores_v2.partner_number
                 and p.active
                where s.id = scores_v2.scorer_id
                  and s.competition_id = scores_v2.competition_id
                  and s.active));
drop policy if exists "operator read" on public.scores_v2;
create policy "operator read" on public.scores_v2
  for select to authenticated using (true);
drop policy if exists "operator insert" on public.scores_v2;
create policy "operator insert" on public.scores_v2
  for insert to authenticated with check (true);
drop policy if exists "operator void" on public.scores_v2;
create policy "operator void" on public.scores_v2
  for update to authenticated using (true) with check (true);

-- voids: operator writes, no anon access.
drop policy if exists "operator all" on public.voids;
create policy "operator all" on public.voids
  for all to authenticated using (true) with check (true);

-- rankings: operator writes, anon read (projector results).
drop policy if exists "anon read" on public.rankings;
create policy "anon read" on public.rankings
  for select to anon using (true);
drop policy if exists "operator all" on public.rankings;
create policy "operator all" on public.rankings
  for all to authenticated using (true) with check (true);

-- ------------------------------------------------------------------ grants

revoke all on public.competitions from anon;
revoke all on public.competitors from anon;
revoke all on public.scores_v2 from anon;
revoke all on public.voids from anon;
revoke all on public.rankings from anon;

grant select on public.competitions to anon;
grant select on public.competitors to anon;
grant update (checked_in) on public.competitors to anon;
grant insert on public.scores_v2 to anon;
grant select on public.rankings to anon;
grant usage, select on all sequences in schema public to anon;

grant select, insert, update, delete on public.competitions to authenticated;
grant select, insert, update, delete on public.competitors to authenticated;
grant select, insert, update (voided) on public.scores_v2 to authenticated;
grant select, insert, update, delete on public.voids to authenticated;
grant select, insert, update, delete on public.rankings to authenticated;
grant usage, select on all sequences in schema public to authenticated;

-- ------------------------------------------------------------- registration

-- QR self-registration: dancers scan the projector registration QR,
-- tap Leader/Follower, and get the next number in that role with a
-- token generated on their phone (only its SHA-256 hash reaches the
-- database). The only anonymous path that creates a competitor; this
-- function runs as its owner and validates everything itself.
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
