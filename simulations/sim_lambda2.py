"""Three follow-ups on lambda, missingness, median polish.

1. Separate penalties: single lam=0.25 vs empirical-Bayes pair
   (lam_skill=1.3, lam_bias=0.3) vs swapped asymmetries.
2. Contamination ladder 10/20/30% gross outliers: Huber (lam=0.25)
   vs median polish vs polish+Huber. Find any crossover.
3. Huber ALS initialized from median polish vs from ridge ALS
   (masking check under boyfriend/outlier contamination).
Harsh world; 9d (6d for test 1). 100 festivals, paired.
"""
import numpy as np, json, warnings
from sim import arrays_for_role, eval_est
from sim_trim import est_huber_als
from sim_boyfriend import gen
from sim_boyfriend2 import apply_scenario, ranks_desc
from sim_huber_c import gross_outliers
from sim_estimator import est_median_polish, est_polish_huber, drop_dances

warnings.filterwarnings('ignore')


def variants_for(rng, edges):
    v = {}
    v['clean'] = (apply_scenario(rng, edges, 'clean', 0.0)[0], {'L': [], 'F': []})
    e2, cells, boosted = apply_scenario(rng, edges, 'infield10', 3.5)
    v['doting'] = (e2, boosted)
    ue = drop_dances(rng, edges)
    v['unequal'] = ([(x[0], x[1], x[2], x[3], x[4], None) for x in ue], {'L': [], 'F': []})
    return v


def test1(rounds, reps=100, seed=61):
    rng = np.random.default_rng(seed)
    combos = {'single_0.25': dict(lam=0.25),
              'EB_1.3_0.3': dict(lam_t=1.3, lam_s=0.3),
              'skill0.25_bias1.0': dict(lam_t=0.25, lam_s=1.0),
              'skill1.0_bias0.25': dict(lam_t=1.0, lam_s=0.25)}
    agg = {s: {k: [] for k in combos} for s in ('clean', 'doting', 'unequal')}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, 'laplace')
        for scen, (e2, boosted) in variants_for(rng, edges).items():
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                for k, kw in combos.items():
                    est = est_huber_als(M, **kw)
                    agg[scen][k].append(eval_est(truth, est)['spearman'])
    return {s: {k: round(float(np.mean(v)), 4) for k, v in row.items()}
            for s, row in agg.items()}


def test2(reps=100, seed=67):
    rng = np.random.default_rng(seed)
    ests = {'huber_0.25': lambda M: est_huber_als(M, lam=0.25),
            'median_polish': lambda M: est_median_polish(M)[0],
            'polish_huber': est_polish_huber}
    agg = {f: {k: [] for k in ests} for f in (0.10, 0.20, 0.30)}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, 9, 'laplace')
        for frac in (0.10, 0.20, 0.30):
            e2 = gross_outliers(rng, edges, frac=frac)
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                for k, fn in ests.items():
                    agg[frac][k].append(eval_est(truth, fn(M))['spearman'])
    return {str(f): {k: round(float(np.mean(v)), 4) for k, v in row.items()}
            for f, row in agg.items()}


def test3(reps=100, seed=71):
    rng = np.random.default_rng(seed)
    agg = {s: {'als_init': [], 'polish_init': []} for s in ('doting', 'outliers')}
    disp = {s: {'als_init': [], 'polish_init': []} for s in ('doting', 'outliers')}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, 9, 'laplace')
        e2, cells, boosted = apply_scenario(rng, edges, 'infield10', 3.5)
        scen_edges = {'doting': (e2, boosted),
                      'outliers': (gross_outliers(rng, edges), {'L': [], 'F': []})}
        for scen, (ee, bst) in scen_edges.items():
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(ee, role, 20, 20)
                tr = ranks_desc(truth)
                col, row, base, R = est_median_polish(M)
                fits = {'als_init': est_huber_als(M, lam=0.25),
                        'polish_init': est_huber_als(M, lam=0.25, init=(col, row - row.mean()))}
                for k, est in fits.items():
                    agg[scen][k].append(eval_est(truth, est)['spearman'])
                    er = ranks_desc(est)
                    for t in bst[role]:
                        disp[scen][k].append(int(tr[t] - er[t]))
    return {s: {k: dict(spearman=round(float(np.mean(agg[s][k])), 4),
                        displacement=round(float(np.mean(disp[s][k])), 2) if disp[s][k] else None)
                for k in agg[s]} for s in agg}


if __name__ == '__main__':
    results = {}
    for rounds in (9, 6):
        results[f'test1_{rounds}d'] = test1(rounds)
        print(f'\n== test1 separate lambdas, harsh {rounds}d ==')
        for scen, row in results[f'test1_{rounds}d'].items():
            print(scen, row)
    results['test2_contamination'] = test2()
    print('\n== test2 contamination ladder, harsh 9d ==')
    for frac, row in results['test2_contamination'].items():
        print(frac, row)
    results['test3_init'] = test3()
    print('\n== test3 polish init vs ALS init, harsh 9d ==')
    for scen, row in results['test3_init'].items():
        print(scen, row)
    with open('results_lambda2.json', 'w') as f:
        json.dump(results, f, indent=2)
