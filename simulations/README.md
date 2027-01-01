# Simulations — deck / whitepaper numbers

Python (numpy/scipy) simulation code behind the numbers in the deck
(`deck/`) and whitepaper (`whitepaper/`). Run from this directory;
scripts import each other (`sim.py` is the shared generative model).

## The deck's numbers
    pip install -r requirements.txt
    python3 deck_numbers.py          # 1000 festivals per figure, all cores

`deck_numbers.py` produces every simulated figure in the deck and writes
`deck_numbers.json` (log: `deck_numbers_output.txt`). It ranks with
`adopted.py`, a numpy copy of the app's `estimator.js` (keep the two in
step). Slide 34 (rater skill) comes from `sim_rater_skill.py` and
`sim_audit.run_noise()`.

- `sim.py` — generative model: 20+20, 3 correlated skill axes,
  rating = 5.5 + 0.8·target skill + 0.4·rater skill + chemistry
  (SD 0.7) + bias (harsh Laplace(0,1) / fair Normal(0,0.4)) +
  noise (SD 0.5/axis), clipped to 1–10, mean of axes. Nobody meets the
  same partner twice (`sim.partners`).

The other scripts are the exploration history. Their saved
`*_output.txt` / `results_*.json` (except the rater-skill ones above) were
made before 31 December 2026, when partners could repeat (so a "9 dance"
festival kept only about 7.4 scores per dancer), three songs with one
partner kept only the last score, and scores were clipped to 0–10. Rerun a
script before quoting its file.
