"""The doting/evil boyfriend scenario.

One rater has a personal interest in one dancer: when he rates her, he
adds a large boost (doting) or a large penalty (evil). The classic
defense is trimming -- drop each dancer's highest and lowest score and
average the rest. Compare that against the recommended method
(ridge + Huber), which softens freak scores and corrects rater bias.

Scenarios, in both test worlds (fair raters: bias Normal(0, 0.4);
harsh raters: bias Laplace(0, 1)) and both dance counts (9, 6):
  clean      no boyfriend
  doting100  every dancer has one score boosted by +3.5 (clipped at 10)
  evil100    every dancer has one score cut by -3.5 (clipped at 0)
  doting25   25% of dancers get one boosted score
  evil25     25% of dancers get one cut score
Methods: recommended (ridge + Huber), trimmed average (drop highest
and lowest, average the rest), simple average, ridge only.
Metrics: Spearman ranking agreement, top 5 found, winner correct.
200 festivals each.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_naive, est_als
from sim_trim import est_huber_als
import sim_tanda as st


def est_trimmed(M):
    """Drop each dancer's highest and lowest received score, average the rest."""
    out = np.empty(M.shape[1])
    for j in range(M.shape[1]):
        v = M[:, j]
        v = np.sort(v[~np.isnan(v)])
        out[j] = v[1:-1].mean() if len(v) > 2 else v.mean()
    return out


def gen(rng, rounds, bias):
    Ls, Lo = st.make_skills(rng, 20)
    Fs, Fo = st.make_skills(rng, 20)
    sev_L = rng.laplace(0, 1.0, 20) if bias == 'laplace' else rng.normal(0, 0.4, 20)
    sev_F = rng.laplace(0, 1.0, 20) if bias == 'laplace' else rng.normal(0, 0.4, 20)
    edges = []
    for r in range(rounds):
        perm = rng.permutation(20)
        for li in range(20):
            fi = int(perm[li])
            chem = rng.normal(0, 0.7)
            rLF = np.clip(5.5 + 0.8 * Fs[fi] + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3), 0, 10)
            rFL = np.clip(5.5 + 0.8 * Ls[li] + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3), 0, 10)
            edges.append(['L', li, 'F', fi, float(rLF.mean())])
            edges.append(['F', fi, 'L', li, float(rFL.mean())])
    return edges, Lo, Fo


def contaminate(rng, edges, delta, prevalence):
    """Shift one received score by delta for a random prevalence of dancers."""
    edges = [list(e) for e in edges]
    for role in ('L', 'F'):
        for ti in range(20):
            if rng.random() >= prevalence:
                continue
            idx = [k for k, e in enumerate(edges) if e[2] == role and e[3] == ti]
            if not idx:
                continue
            k = idx[rng.integers(len(idx))]
            edges[k][4] = float(np.clip(edges[k][4] + delta, 0, 10))
    return [(e[0], e[1], e[2], e[3], e[4], None) for e in edges]


METHODS = {
    'recommended': lambda M: est_huber_als(M),
    'trimmed': est_trimmed,
    'simple': est_naive,
    'ridge': lambda M: est_als(M)[0],
}

SCENARIOS = {
    'clean': (0.0, 0.0),
    'doting100': (3.5, 1.0),
    'evil100': (-3.5, 1.0),
    'doting25': (3.5, 0.25),
    'evil25': (-3.5, 0.25),
}


def run(world, rounds, reps=200, seed=13):
    rng = np.random.default_rng(seed)
    agg = {s: {m: [] for m in METHODS} for s in SCENARIOS}
    win = {s: {m: [] for m in METHODS} for s in SCENARIOS}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, world)
        for scen, (delta, prev) in SCENARIOS.items():
            e2 = contaminate(rng, edges, delta, prev) if prev > 0 else \
                [(e[0], e[1], e[2], e[3], e[4], None) for e in edges]
            for M, truth in ((arrays_for_role(e2, 'L', 20, 20), Lo),
                             (arrays_for_role(e2, 'F', 20, 20), Fo)):
                for m, fn in METHODS.items():
                    est = fn(M)
                    agg[scen][m].append(eval_est(truth, est))
                    win[scen][m].append(int(np.argmax(est) == np.argmax(truth)))
    out = {}
    for scen in SCENARIOS:
        out[scen] = {}
        for m in METHODS:
            rows = agg[scen][m]
            out[scen][m] = dict(
                spearman=round(float(np.mean([x['spearman'] for x in rows])), 3),
                top5=round(float(np.mean([x['top5'] for x in rows])), 2),
                winner=round(float(np.mean(win[scen][m])), 3))
    return out


if __name__ == '__main__':
    results = {}
    for world in ('laplace', 'normal'):
        for rounds in (9, 6):
            key = f'{world}_{rounds}dances'
            results[key] = run(world, rounds)
            print(f'\n== {key} ==')
            for scen, methods in results[key].items():
                print(scen, {m: v['spearman'] for m, v in methods.items()})
                print('   top5', {m: v['top5'] for m, v in methods.items()},
                      'winner', {m: v['winner'] for m, v in methods.items()})
    with open('results_boyfriend.json', 'w') as f:
        json.dump(results, f, indent=2)
