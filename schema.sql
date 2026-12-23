-- Tango Ratings — current schema (single competition)
-- Run in Supabase SQL Editor.

create table public.submissions (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  client_uuid text unique,               -- idempotency: retries can't double-count
  scorer_role text not null check (scorer_role in ('leader','follower')),
  scorer_number int not null check (scorer_number between 1 and 99),
  partner_number int not null check (partner_number between 1 and 99),
  musicality numeric(3,1) not null check (musicality between 0 and 10),
  movement   numeric(3,1) not null check (movement   between 0 and 10),
  connection numeric(3,1) not null check (connection between 0 and 10)
  -- NB: no scorer<>partner check: numbering is per role,
  -- leader #5 and follower #5 are different people.
);

alter table public.submissions enable row level security;

-- Phones may insert scores.
create policy "anon insert" on public.submissions
  for insert to anon with check (true);

-- TEST ONLY: anyone with the publishable key can read (operator view).
-- Replace with operator-only read before a real event (sealed scores).
create policy "anon select test" on public.submissions
  for select to anon using (true);

-- No update/delete policies: rows cannot be edited or wiped via the API.

grant select, insert on public.submissions to anon;
grant usage, select on sequence public.submissions_id_seq to anon;

-- Reset between tests / before the event:
-- truncate public.submissions restart identity;
