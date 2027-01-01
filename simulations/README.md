# Simulations — deck / whitepaper numbers

Python (numpy/scipy) simulation code behind the numbers in the deck
(`deck/`) and whitepaper (`whitepaper/`). Run from this directory;
scripts import each other (`sim.py` is the shared generative model).

## Canonical numbers
- `sim_canonical_eb.py` → `sim_canonical_eb_output.txt`,
  `results_canonical_eb.json`
  Harsh/fair × 9/6 dances: Spearman, winner, podium for the adopted
  method (Huber c=1.345 + empirical-Bayes shrinkage λ_skill=1.3,
  λ_bias=0.3), plain average, median polish.
  Deck TL;DR: 9d 0.88 / 60% / 91%; 6d 0.84 / 54% / 85%.
- `sim_boyfriend_final.py` → boyfriend displacement / podium-steal
  (deck: ~1.4 places, ~4%).
- `sim_estimator.py`, `sim_huber_c.py`, `sim_lambda.py`,
  `sim_lambda2.py`, `sim_eb_estimate.py` — estimator comparisons,
  Huber constant sweep, shrinkage λ, EB λ estimation.
- `sim_tanda.py` — rotating vs same-partner tandas.
- `sim.py` — generative model: 20+20, 3 correlated skill axes,
  rating = 5.5 + 0.8·target skill + 0.4·rater skill + chemistry
  (SD 0.7) + bias (harsh Laplace(0,1) / fair Normal(0,0.4)) +
  noise (SD 0.5/axis), clipped 0–10, mean of axes.

Remaining scripts are the exploration history (trimming, lasso/
elastic-net/glinternet, interaction, rater-skill, sparse, audit,
multistage) with their `*_output.txt` / `results_*.json` alongside.
Note: older scripts say "suggested method"; final name is
"adopted method" — same estimator.
