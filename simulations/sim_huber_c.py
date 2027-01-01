"""Calibrate Huber's c (delta = c * sigma_MAD) empirically.

Sweep c in {0.8, 1.0, 1.345, 1.8, 2.5, inf(=ridge)} across scenarios
(clean, doting/evil boyfriend at 10% in-field, 10% gross outliers),
paired on the same festivals. Settings: harsh 9d, fair 9d, harsh 6d.
Metrics: Spearman; boosted-dancer displacement where applicable.
Report per-scenario best c and worst-case regret of each c.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_als
from sim_trim import est_huber_als
from sim_boyfriend import gen
from sim_boyfriend2 import apply_scenario, ranks_desc

CS = [0.8, 1.0, 1.345, 1.8, 2.5, float('inf')]


def gross_outliers(rng, edges, frac=0.10, shift=3.0):
    e = [list(x) for x in edges]
    for x in e:
        if rng.random() < frac:
            x[4] = float(np.clip(x[4] + rng.choice([-shift, shift]), 1, 10))
    return [(x[0], x[1], x[2], x[3], x[4], None) for x in e]


def run(world, rounds, reps=100, seed=41):
    rng = np.random.default_rng(seed)
    scenarios = ['clean', 'doting_infield10', 'evil_infield10', 'outliers10']
    agg = {s: {c: [] for c in CS} for s in scenarios}
    disp = {s: {c: [] for c in CS} for s in scenarios}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, world)
        variants = {}
        variants['clean'] = (apply_scenario(rng, edges, 'clean', 0.0)[0], {'L': [], 'F': []})
        for scen, delta in [('doting_infield10', 3.5), ('evil_infield10', -3.5)]:
            e2, cells, boosted = apply_scenario(rng, edges, 'infield10', delta)
            variants[scen] = (e2, boosted)
        variants['outliers10'] = (gross_outliers(rng, edges), {'L': [], 'F': []})
        for scen in scenarios:
            e2, boosted = variants[scen]
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                tr = ranks_desc(truth)
                for c in CS:
                    est = est_als(M)[0] if np.isinf(c) else est_huber_als(M, c=c)
                    agg[scen][c].append(eval_est(truth, est)['spearman'])
                    er = ranks_desc(est)
                    for t in boosted[role]:
                        disp[scen][c].append(abs(int(tr[t] - er[t])))
    out = {}
    for scen in scenarios:
        out[scen] = {str(c): dict(
            spearman=round(float(np.mean(agg[scen][c])), 4),
            abs_displacement=round(float(np.mean(disp[scen][c])), 2) if disp[scen][c] else None)
            for c in CS}
    return out


if __name__ == '__main__':
    results = {}
    for label, world, rounds in [('harsh_9d', 'laplace', 9),
                                 ('fair_9d', 'normal', 9),
                                 ('harsh_6d', 'laplace', 6)]:
        results[label] = run(world, rounds)
        print(f'\n== {label} ==')
        for scen, row in results[label].items():
            print(scen, {c: row[c]['spearman'] for c in row})
            print('   |disp|', {c: row[c]['abs_displacement'] for c in row})
        # worst-case regret across scenarios, by Spearman
        print('worst-case regret vs best c per scenario:')
        for c in CS:
            regrets = []
            for scen in results[label]:
                best = max(results[label][scen][k]['spearman'] for k in results[label][scen])
                regrets.append(best - results[label][scen][str(c)]['spearman'])
            print(f'  c={c}: max regret {max(regrets):.4f}, mean regret {np.mean(regrets):.4f}')
    with open('results_huber_c.json', 'w') as f:
        json.dump(results, f, indent=2)
