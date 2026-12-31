# Tango Ratings

Competitor-judged Jack & Jill scoring for Argentine tango.
First use: San Diego Tango Festival, 2 January 2027.

Instead of a small panel of judges, every competitor scores every partner
they dance with. Partners are drawn randomly on the floor, one song per
dance. Each score is a judgement of the partner on three axes —
**musicality** (dancing with the music: timing, phrasing, pauses),
**technique** (balance, walk, embrace, clarity of lead/follow), and
**teamwork** (adapting to this partner: listening, comfort, recovery)
— on a 0–10 scale
(0 beginner, 5 average, 10 pro, decimals allowed). Leaders and followers
are ranked in separate pools. Scores are sealed until the last dance.

Raw averages would reward dancers who happened to draw lenient partners.
The estimator therefore separates three things in every score:

```
score = group average + skill estimate + rater bias + noise
```

and estimates skill and rater bias jointly (modified median polish:
alternating row/column sweeps with Huber-weighted means instead of
medians), with Huber softening of freak scores and empirical-Bayes
shrinkage estimated from each event's own scores. Simulations from known
truth: with 9 dances and harsh, widely-varying raters, the ranking
recovers the true order with Spearman ≈ 0.88 and puts the true best
dancer on the podium ≈ 91% of the time, vs 0.76 / 73% for a plain
average. Full method, simulations and deck: see the project notes
(competitor-judged Jack & Jill scoring system).

Paper score cards are the no-phone fallback: one universal
mark-the-line business card (Avery 28371/8371) — circle Leader or
Follower, write your number and your partner's, mark each axis.

## Distributables in this repo

- `deck/` — presentation (36 slides, native PPTX; competitor section
  slides 14-21)
- `whitepaper/` — finalized white paper (PDF + LaTeX source + BibTeX);
  adopted method, median polish (Tukey 1977) as foundation
- `print/name-tags/` — 100 number-only name tags (L1-L50 navy,
  F1-F50 green) for 2x4in labels + generator script
- `print/score-cards/` — universal mark-the-line business cards,
  print PDF + generator + preview
- `promo/` — Beam promo images (Facebook cover/post, website hero)
- App at repo root: `index.html` (scoring), `display.html`
  (projector), `admin.html` (operator); `estimator.R`; `schema.sql` (final-state database schema)

## Architecture

- **Front end:** one self-contained `index.html` (no dependencies),
  hosted as a static page (GitHub Pages). Opened on competitors' phones
  via QR code; no install, no login. Identity = role + competitor
  number, remembered per phone (`localStorage`).
- **Backend:** Supabase (free tier) Postgres, accessed directly from the
  page via PostgREST. The embedded publishable key is public by design;
  row-level security does the guarding: phones may `INSERT` scores,
  nobody may `UPDATE`/`DELETE` through the API.
- **Idempotency:** each submission carries a client-generated
  `client_uuid` with a unique constraint, so a retry after a lost
  response cannot double-count a dance.
- **Operator view:** counts by role, submissions table, plain-average
  ranking preview (test only — the real estimator runs offline on the
  exported table).

## Estimator (R)

`estimator.R` — base R only, no packages. Port of the Python simulation
code, verified by simulation (harsh raters, 9 dances: Spearman ~0.9 vs
~0.8 plain average in a quick 30-festival check).

```bash
Rscript estimator.R submissions.csv   # export from Supabase table editor
```

Prints leader and follower rankings with the estimated shrinkage
lambdas, plain averages alongside for comparison.

## Database setup

Run `schema.sql` in the Supabase SQL Editor, then put your project URL
and publishable key at the top of the `<script>` in `index.html`
(`API` and `KEY` constants).

> Free-tier note: Supabase pauses free projects after ~1 week of
> inactivity. Ping or resume the project before the event. There are no
> automatic backups on the free tier — export the table after the event.

## Current state / roadmap

Working: single-competition score entry + operator view, verified
end-to-end against the live database.

Flowchart redesign (built 2026-12-23):
- admin.html is phase-driven: setup -> checkin -> live -> closed ->
  published -> archived, one primary panel per phase, phase stepper,
  back-a-phase with confirm. Check-in panel with counts, no-show
  drop, individual paper-dancer add. Live round lifecycle:
  start round (dance) -> open scoring -> end & start next; reopen
  round; elapsed/projected-finish clock. Exceptions in Live: manual
  score entry (dead phone/paper/late/correction), paper dancer,
  drop/identity-link. Void sets scores_v2.voided and frees the slot for a
  corrected score. Publish only from closed (override confirm),
  supersede confirm, then export/archive prompts. Scores list is
  filterable, all rows. Rankings sanity flags + rankings CSV.
- index.html competition mode (?c=): identity restored from stored
  token (from self-registration); without a token submission is
  blocked ("register via the QR code at check-in"); Operator tab and
  role/own-number entry hidden.
- registration routes (2026-12-31): phone
  self-registration — projector shows a registration QR during
  setup/check-in (display.html?c=<id>), dancer scans
  index.html?c=<id>&register=1, taps Leader/Follower, the
  register_dancer RPC assigns the next number in that role (cap 50
  active per role, setup/checkin phase only) and the phone keeps the
  token; re-scanning on the same phone shows the existing identity.
  No-phone dancers: operator adds them individually as a paper
  dancer in admin (first/last name + optional middle initial, next
  number, same pool), hands over the matching name tag and paper
  score cards; scores entered manually. No pre-generated roster:
  every dancer is added individually, by QR self-registration or by
  the operator. Roster shows phone/paper per dancer
  (competitors.registration).
- display.html?c=<id>: footer round buttons hidden (admin controls
  rounds); display.html?c=<id>&results=1: projector results view,
  latest published batch, navy/green columns.
- pairings (2026-12-28): admin Live panel
  randomizes each round's pairings (auto on round start, re-randomize
  button; avoids repeat partners incl. pairs revealed by scores,
  rotates sit-outs fairly when roles are unequal). Projector shows
  the pairings table ("Find your partner", navy/green chips, sit-outs
  listed) while dancing and stays up when scoring opens, with a
  "Scoring open — enter your partner's number on your phone / paper
  card" instruction (identity is already locked on registered
  phones, so no scoring QRs). Registration QR shows only during
  setup/check-in; latecomers are added by the operator (paper, with
  optional identity link). Stored in competitions.pairings jsonb.

Competition mode (built 2026-12-23):
- admin.html: password-gated competition admin — create/archive/
  delete-empty competitions, individual paper-dancer adds,
  drop/restore, identity-link recovery,
  round open/end/next, live scores, void (originals immutable),
  estimator rankings + publish to rankings table, CSV export
- index.html?c=<id>&t=<token>: identity-link mode, identity locked,
  roster validation, one submission per round enforced by unique
  constraint; display.html?c=<id> projector follows admin round state
- tables: competitions, competitors, scores_v2 (append-only),
  voids, rankings

Originally planned (v2):
- `competitions` and `competitors` tables; create/archive/delete
  competitions, add/drop/edit competitors, check-in
- open/close scoring per competition; per-competition QR/link
- per-round QR codes (Boris, 2026-12-23): admin displays a QR per
  round, with leader/follower variants, encoding competition + round
  + role. Scanning locks role and round on the scoring page. A unique
  constraint on (competition, round, scorer role, scorer number)
  makes duplicate submission in a round impossible, and submissions
  are accepted only while that round is open. One admin suffices if
  the codes are projected or shown on signs per side of the floor;
  two admins only if the floor is split.
- identity tokens: self-registration generates a unique secret token
  on the dancer's phone (only its hash is stored), locking identity
  (role + number); typed own-number goes away. The operator can issue
  a replacement identity link (old token revoked) for a lost/dead
  phone. Combined with the per-round projector QR (presence in the
  room, round open), this is the two-factor design. Paper score
  cards remain the no-phone fallback, entered by the operator under
  the dancer's identity.
- roster validation (partner must exist, opposite role)
- operator login (Supabase Auth); operator-only read so scores stay
  sealed; void/edit a submission with audit trail
- duplicate-pair flagging; CSV export of scores and rankings
- raw scores are immutable (Boris, 2026-12-23): submissions are
  append-only, never edited or overwritten in place. Corrections,
  voiding and computed rankings live in separate tables that
  reference the original rows, and a new competition gets its own
  rows/table rather than replacing the previous event's scores.
- rankings computed with the full estimator, not plain average

## Security notes

- Never commit the Supabase secret/service-role key or database
  password. Only the publishable key belongs in `index.html`.
- Operator writes require Supabase Auth. Dancer-facing inserts are
  constrained by row-level security; see `schema.sql`.
