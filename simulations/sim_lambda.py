"""How much ridge do we actually need? Sweep lambda for Huber ALS.

lambda in {0.1, 0.25, 0.5, 1.0} (0 and 2 already measured).
Scenarios: clean, doting boyfriend, unequal counts clean/doting.
Settings: harsh 9d, harsh 6d. Count NaN failures.
"""
import numpy as np, json, warnings
from sim import arrays_for_role, eval_est
from sim_trim import est_huber_als
from sim_boyfriend import gen
from sim_boyfriend2 import apply_scenario, ranks_desc
from sim_estimator import drop_dances

LAMS = [0.1, 0.25, 0.5, 1.0]


def run(world, rounds, reps=100, seed=53):
    rng = np.random.default_rng(seed)
    scenarios = ['clean', 'doting_infield10', 'unequal_clean', 'unequal_doting']
    agg = {s: {l: [] for l in LAMS} for s in scenarios}
    fails = {s: {l: 0 for l in LAMS} for s in scenarios}
    disp = {s: {l: [] for l in LAMS} for s in scenarios}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, world)
        variants = {}
        variants['clean'] = (apply_scenario(rng, edges, 'clean', 0.0)[0], {'L': [], 'F': []})
        e2, cells, boosted = apply_scenario(rng, edges, 'infield10', 3.5)
        variants['doting_infield10'] = (e2, boosted)
        ue = drop_dances(rng, edges)
        variants['unequal_clean'] = (
            [(x[0], x[1], x[2], x[3], x[4], None) for x in ue], {'L': [], 'F': []})
        e2, cells, boosted = apply_scenario(rng, ue, 'infield10', 3.5)
        variants['unequal_doting'] = (e2, boosted)
        for scen in scenarios:
            e2, boosted = variants[scen]
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                tr = ranks_desc(truth)
                for lam in LAMS:
                    with warnings.catch_warnings():
                        warnings.simplefilter('ignore')
                        est = est_huber_als(M, lam=lam)
                    if not np.all(np.isfinite(est)):
                        fails[scen][lam] += 1
                        continue
                    agg[scen][lam].append(eval_est(truth, est)['spearman'])
                    er = ranks_desc(est)
                    for t in boosted[role]:
                        disp[scen][lam].append(int(tr[t] - er[t]))
    out = {}
    for scen in scenarios:
        out[scen] = {str(l): dict(
            spearman=round(float(np.mean(agg[scen][l])), 4) if agg[scen][l] else None,
            failures=fails[scen][l],
            displacement=round(float(np.mean(disp[scen][l])), 2) if disp[scen][l] else None)
            for l in LAMS}
    return out


if __name__ == '__main__':
    results = {}
    for label, world, rounds in [('harsh_9d', 'laplace', 9), ('harsh_6d', 'laplace', 6)]:
        results[label] = run(world, rounds)
        print(f'\n== {label} ==')
        for scen, row in results[label].items():
            print(scen, {l: row[l]['spearman'] for l in row},
                  'fails', {l: row[l]['failures'] for l in row},
                  'disp', {l: row[l]['displacement'] for l in row})
    with open('results_lambda.json', 'w') as f:
        json.dump(results, f, indent=2)
