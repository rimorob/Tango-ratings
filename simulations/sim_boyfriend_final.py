"""Boyfriend numbers at slide grade: 600 festivals, all methods paired.

Harsh world, 9 dances, doting and evil, 10% in-field.
Methods: suggested (EB shrinkage), old ridge lam=2, single lam=0.25,
trimmed, plain, median polish, oracle (perfect freak removal).
Metrics: Spearman, displacement, podium-steal.
"""
import numpy as np, json, warnings
from sim import arrays_for_role, eval_est, est_naive
from sim_trim import est_huber_als
from sim_boyfriend import gen, est_trimmed
from sim_boyfriend2 import apply_scenario, ranks_desc, est_oracle
from sim_estimator import est_median_polish

warnings.filterwarnings('ignore')

METHODS = {
    'suggested_EB': lambda M, rng, cells: est_huber_als(M, lam_t=1.3, lam_s=0.3),
    'ridge_lam2': lambda M, rng, cells: est_huber_als(M, lam=2.0),
    'single_0.25': lambda M, rng, cells: est_huber_als(M, lam=0.25),
    'trimmed': lambda M, rng, cells: est_trimmed(M),
    'plain': lambda M, rng, cells: est_naive(M),
    'polish': lambda M, rng, cells: est_median_polish(M)[0],
    'oracle': lambda M, rng, cells: est_oracle(M, rng, cells),
}


def run(delta, reps=600, seed=127):
    rng = np.random.default_rng(seed)
    agg = {m: [] for m in METHODS}
    disp = {m: [] for m in METHODS}
    steal = {m: [] for m in METHODS}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, 9, 'laplace')
        e2, cells, boosted = apply_scenario(rng, edges, 'infield10', delta)
        for role, truth in (('L', Lo), ('F', Fo)):
            M = arrays_for_role(e2, role, 20, 20)
            tr = ranks_desc(truth)
            for m, fn in METHODS.items():
                est = fn(M, rng, cells[role])
                agg[m].append(eval_est(truth, est)['spearman'])
                er = ranks_desc(est)
                for t in boosted[role]:
                    disp[m].append(int(tr[t] - er[t]))
                    steal[m].append(int(er[t] <= 3 and tr[t] > 5))
    return {m: dict(spearman=round(float(np.mean(agg[m])), 4),
                    displacement=round(float(np.mean(disp[m])), 2),
                    disp_se=round(float(np.std(disp[m]) / np.sqrt(len(disp[m]))), 3),
                    steal=round(float(np.mean(steal[m])), 3),
                    n_boosted=len(disp[m])) for m in METHODS}


if __name__ == '__main__':
    results = {'doting': run(3.5), 'evil': run(-3.5)}
    for scen, row in results.items():
        print(scen)
        for m, v in row.items():
            print(' ', m, v)
    with open('results_boyfriend_final.json', 'w') as f:
        json.dump(results, f, indent=2)
