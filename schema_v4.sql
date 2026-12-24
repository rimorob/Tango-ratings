-- Tango Ratings v4: operator-only Supabase Auth.
-- BEFORE running: Dashboard -> Authentication -> Users -> Add user
-- (your email + a password you choose; tick auto-confirm).
-- Dancers stay anon: insert scores, read what's needed, check in.
-- Operator (authenticated) gets all writes. Policy names match schema_v2.

-- competitions: anon read only; operator writes
drop policy if exists "anon write" on public.competitions;
drop policy if exists "anon update" on public.competitions;
drop policy if exists "anon delete" on public.competitions;
create policy "operator all" on public.competitions for all to authenticated using (true) with check (true);
revoke insert, update, delete on public.competitions from anon;
grant select, insert, update, delete on public.competitions to authenticated;

-- competitors: anon read + check-in column update only; operator writes
drop policy if exists "anon write" on public.competitors;
drop policy if exists "anon delete" on public.competitors;
-- "anon update" policy stays, but column grant below limits it to checked_in
create policy "operator all" on public.competitors for all to authenticated using (true) with check (true);
revoke insert, delete, update on public.competitors from anon;
grant update (checked_in) on public.competitors to anon;
grant select, insert, update, delete on public.competitors to authenticated;

-- scores_v2: anon read + insert; void is operator-only now
drop policy if exists "anon void" on public.scores_v2;
create policy "operator void" on public.scores_v2 for update to authenticated using (true) with check (true);
create policy "operator read" on public.scores_v2 for select to authenticated using (true);
create policy "operator insert" on public.scores_v2 for insert to authenticated with check (true);
revoke update on public.scores_v2 from anon;
revoke update (voided) on public.scores_v2 from anon;
grant select, insert, update (voided) on public.scores_v2 to authenticated;

-- voids: operator writes, anon read
drop policy if exists "anon write" on public.voids;
create policy "operator all" on public.voids for all to authenticated using (true) with check (true);
revoke insert, update, delete on public.voids from anon;
grant select, insert, update, delete on public.voids to authenticated;

-- rankings: operator writes, anon read (projector results)
drop policy if exists "anon write" on public.rankings;
create policy "operator all" on public.rankings for all to authenticated using (true) with check (true);
revoke insert, update, delete on public.rankings from anon;
grant select, insert, update, delete on public.rankings to authenticated;

grant usage, select on all sequences in schema public to authenticated;
