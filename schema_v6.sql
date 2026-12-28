-- schema_v6: per-round random pairings, written by operator admin,
-- read by projector display. Run in Supabase SQL editor.
alter table competitions add column if not exists pairings jsonb;
