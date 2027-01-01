# Tango Ratings

Competitor-judged Jack & Jill scoring for Argentine tango.
First use: San Diego Tango Festival, 2 January 2027.

Instead of a small panel of judges, every competitor scores every partner
they dance with. Partners are drawn randomly on the floor, one song per
dance. Each score is a judgement of the partner on three axes —
**musicality** (dancing with the music: timing, phrasing, pauses),
**technique** (balance, walk, embrace, clarity of lead/follow), and
**teamwork** (adapting to this partner: listening, comfort, recovery)
— on a 1–10 scale
(1 beginner, middle average, 10 pro, decimals allowed). Leaders and followers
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
- App at repo root: `index.html` (dancer phones), `admin.html`
  (operator), `display.html` (projector); `estimator.R`;
  `schema.sql` (final-state database schema)
- `classic/` — the previous interface, kept as a fallback
  (`classic/admin.html`, etc.)

## Architecture

- **Front end:** static pages on GitHub Pages, no build step. Small
  Preact + htm app per page: `dancer.js`, `operator.js`,
  `projector.js`, sharing `common.js` and `app.css`. `pairing.js` draws
  the partners; `estimator.js` is the JavaScript port of
  `estimator.R` (keep the two in step). Everything is served from this
  repo (`vendor/`), no outside script server.
- **Backend:** Supabase (free tier) Postgres, accessed from the pages
  via PostgREST. The publishable key is public by design.
- **Idempotency:** each score carries a client-generated `client_uuid`,
  kept across retries, so a lost reply cannot double-count a dance.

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
and publishable key in `common.js` (`SUPABASE` and `KEY`).

> Free-tier note: Supabase pauses free projects after ~1 week of
> inactivity. Ping or resume the project before the event. There are no
> automatic backups on the free tier — export the table after the event.

## Current state / roadmap

**Operator** (computer first, also works on a phone): one screen, one
big button that moves the night along: Start round 1 → Open scoring →
Start round N → Finish → Publish. There is no preset number of rounds
(ceiling 30; about 9 gives reliable results). Rare cases are under
"Fix something": add a dancer without a phone, enter a paper card, undo
a score, someone left or changed phone, shuffle this round again.

**Dancer:** register once (name, then "I lead" / "I follow"), which
counts as checking in. Then: your number, your partner, and three
1–10 score lines (to one decimal) with one Send button.

**Projector** (`display.html?c=<id>`): follows the night by itself —
registration QR, pairs, "score your partner", results after publishing.

**Publishing:** the operator's browser runs the estimator and stores the
adjusted scores. The projector shows the top 10 per role; every dancer's phone
shows the full standings with their own row highlighted.

Pairings avoid repeat partners; when roles are unequal, sit-outs rotate
fairly and never fall on the same dancer twice running if avoidable.

Finishing needs every score, unless the missing couples are given a bye (their
scores for that round then do not count). The next round may start with cards
still to type in; the round after that cannot start until they are entered.

Dancers can be added or dropped between rounds. A drop takes effect when the
next pairs are drawn, so the dance just finished can still be scored.

Nobody dances with the same partner twice. A round is drawn only if at least half
of the possible couples get a new partner (the rest sit out); otherwise the
competition finishes. A late dancer is accepted only if at least three such
rounds would remain with them included.

Dancers can change a
score until the round closes. Paper cards and corrections go in the score sheet.

Raw scores are immutable: a change voids the old row and adds a new one. This
needs `migrate_score_changes.sql` on the database.

## Security notes

- Never commit the Supabase secret/service-role key or database
  password. Only the publishable key belongs in `common.js`.
- Operator writes require Supabase Auth. Dancer-facing inserts are
  constrained by row-level security; see `schema.sql`.
