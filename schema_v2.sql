-- Tango Ratings v2 schema. Run once in Supabase SQL Editor.
-- Raw scores are append-only: no update/delete policies on scores_v2.
-- Corrections/voids and rankings live in separate tables.

create table if not exists public.competitions (
  id bigint generated always as identity primary key,
  name text not null,
  dances int not null default 9,
  current_round int not null default 0,
  round_open boolean not null default false,
  archived boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.competitors (
  id bigint generated always as identity primary key,
  competition_id bigint not null references public.competitions(id),
  role text not null check (role in ('leader','follower')),
  number int not null check (number between 1 and 99),
  name text,
  token_hash text not null,
  active boolean not null default true,
  checked_in boolean not null default false,
  created_at timestamptz not null default now(),
  unique (competition_id, role, number)
);

create table if not exists public.scores_v2 (
  id bigint generated always as identity primary key,
  competition_id bigint not null references public.competitions(id),
  round int not null check (round >= 1),
  scorer_id bigint not null references public.competitors(id),
  partner_number int not null check (partner_number between 1 and 99),
  musicality numeric not null check (musicality between 0 and 10),
  movement numeric not null check (movement between 0 and 10),
  connection numeric not null check (connection between 0 and 10),
  client_uuid text unique,
  created_at timestamptz not null default now(),
  unique (competition_id, round, scorer_id)
);

create table if not exists public.voids (
  id bigint generated always as identity primary key,
  score_id bigint not null references public.scores_v2(id),
  reason text,
  created_at timestamptz not null default now()
);

create table if not exists public.rankings (
  id bigint generated always as identity primary key,
  competition_id bigint not null references public.competitions(id),
  role text not null check (role in ('leader','follower')),
  number int not null,
  score numeric not null,
  scores_received int not null,
  published_at timestamptz not null default now()
);

alter table public.competitions enable row level security;
alter table public.competitors enable row level security;
alter table public.scores_v2 enable row level security;
alter table public.voids enable row level security;
alter table public.rankings enable row level security;

-- Read-only exposure accepted by Boris 2026-12-23. Admin writes go
-- through the same anon role, gated in the UI by the operator
-- password. scores_v2 deliberately has NO update/delete policy:
-- original scores stay; void via public.voids instead.
create policy "anon read" on public.competitions for select to anon using (true);
create policy "anon write" on public.competitions for insert to anon with check (true);
create policy "anon update" on public.competitions for update to anon using (true) with check (true);
create policy "anon delete" on public.competitions for delete to anon using (true);

create policy "anon read" on public.competitors for select to anon using (true);
create policy "anon write" on public.competitors for insert to anon with check (true);
create policy "anon update" on public.competitors for update to anon using (true) with check (true);
create policy "anon delete" on public.competitors for delete to anon using (true);

create policy "anon read" on public.scores_v2 for select to anon using (true);
create policy "anon write" on public.scores_v2 for insert to anon with check (true);

create policy "anon read" on public.voids for select to anon using (true);
create policy "anon write" on public.voids for insert to anon with check (true);

create policy "anon read" on public.rankings for select to anon using (true);
create policy "anon write" on public.rankings for insert to anon with check (true);

grant select, insert, update, delete on public.competitions to anon;
grant select, insert, update, delete on public.competitors to anon;
grant select, insert on public.scores_v2 to anon;
grant select, insert on public.voids to anon;
grant select, insert on public.rankings to anon;
grant usage, select on all sequences in schema public to anon;
