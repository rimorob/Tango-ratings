"""Canonical numbers at the suggested estimator + median polish comparison.

Suggested method: bias correction + Huber softening (c=1.345, MAD scale)
+ empirical-Bayes shrinkage (lam_skill=1.3, lam_bias=0.3).
Comparator: median polish. Reference: plain average.

Canonical cells: harsh/fair x 9d (200 festivals) / 6d (400 festivals):
Spearman, winner, exact podium, best-on-podium, top5 for suggested
and plain average; Spearman for median polish.
Boyfriend (doting/evil, 10% in-field): displacement + podium-steal,
suggested vs polish (harsh 9d/6d, fair 9d).
Outliers 10%/30% and unequal counts (harsh 9d): suggested vs polish.
Also dumps announced-podium true-rank rows (harsh 9d, suggested)
for the podium visual.
"""
import numpy as np, json, warnings
from sim import arrays_for_role, eval_est, est_naive
from sim_trim import est_huber_als
from sim_boyfriend import gen
from sim_boyfriend2 import apply_scenario, ranks_desc
from sim_huber_c import gross_outliers
from sim_estimator import est_median_polish, drop_dances

warnings.filterwarnings('ignore')


def suggested(M):
    return est_huber_als(M, lam_t=1.3, lam_s=0.3)


def podium_stats(truth, est):
    tr, er = ranks_desc(truth), ranks_desc(est)
    announced = [int(tr[i]) for i in np.argsort(er)[:3]]
    return dict(winner=int(announced[0] == 1),
                exact=int(announced == [1, 2, 3]),
                best_on_podium=int(1 in announced),
                announced=announced)


def canonical(world, rounds, reps, seed):
    rng = np.random.default_rng(seed)
    agg = {m: [] for m in ('suggested', 'plain', 'polish')}
    pod = {m: [] for m in ('suggested', 'plain')}
    rows = []
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, world)
        e2 = apply_scenario(rng, edges, 'clean', 0.0)[0]
        for role, truth in (('L', Lo), ('F', Fo)):
            M = arrays_for_role(e2, role, 20, 20)
            ests = {'suggested': suggested(M), 'plain': est_naive(M),
                    'polish': est_median_polish(M)[0]}
            for m, est in ests.items():
                agg[m].append(eval_est(truth, est))
                if m in pod:
                    ps = podium_stats(truth, est)
                    pod[m].append(ps)
                    if m == 'suggested':
                        rows.append(ps['announced'])
    out = {}
    for m in agg:
        out[m] = dict(spearman=round(float(np.mean([x['spearman'] for x in agg[m]])), 4),
                      top5=round(float(np.mean([x['top5'] for x in agg[m]])), 2))
        if m in pod:
            out[m].update(
                winner=round(float(np.mean([x['winner'] for x in pod[m]])), 3),
                exact_podium=round(float(np.mean([x['exact'] for x in pod[m]])), 3),
                best_on_podium=round(float(np.mean([x['best_on_podium'] for x in pod[m]])), 3))
    return out, rows


def boyfriend(world, rounds, reps, seed):
    rng = np.random.default_rng(seed)
    out = {}
    for scen, delta in [('doting', 3.5), ('evil', -3.5)]:
        agg = {m: [] for m in ('suggested', 'polish')}
        disp = {m: [] for m in agg}
        steal = {m: [] for m in agg}
        for _ in range(reps):
            edges, Lo, Fo = gen(rng, rounds, world)
            e2, cells, boosted = apply_scenario(rng, edges, 'infield10', delta)
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                tr = ranks_desc(truth)
                for m, fn in [('suggested', suggested),
                              ('polish', lambda M: est_median_polish(M)[0])]:
                    est = fn(M)
                    agg[m].append(eval_est(truth, est)['spearman'])
                    er = ranks_desc(est)
                    for t in boosted[role]:
                        disp[m].append(int(tr[t] - er[t]))
                        steal[m].append(int(er[t] <= 3 and tr[t] > 5))
        out[scen] = {m: dict(spearman=round(float(np.mean(agg[m])), 4),
                             displacement=round(float(np.mean(disp[m])), 2),
                             steal=round(float(np.mean(steal[m])), 3)) for m in agg}
    return out


def stress(reps=200, seed=83):
    rng = np.random.default_rng(seed)
    agg = {s: {m: [] for m in ('suggested', 'polish')}
           for s in ('outliers10', 'outliers30', 'unequal')}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, 9, 'laplace')
        variants = {'outliers10': gross_outliers(rng, edges, frac=0.10),
                    'outliers30': gross_outliers(rng, edges, frac=0.30),
                    'unequal': [(x[0], x[1], x[2], x[3], x[4], None)
                                for x in drop_dances(rng, edges)]}
        for scen, e2 in variants.items():
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                agg[scen]['suggested'].append(eval_est(truth, suggested(M))['spearman'])
                agg[scen]['polish'].append(eval_est(truth, est_median_polish(M)[0])['spearman'])
    return {s: {m: round(float(np.mean(v)), 4) for m, v in row.items()}
            for s, row in agg.items()}


if __name__ == '__main__':
    results = {}
    for label, world, rounds, reps, seed in [
            ('harsh_9d', 'laplace', 9, 200, 101), ('harsh_6d', 'laplace', 6, 400, 103),
            ('fair_9d', 'normal', 9, 200, 107), ('fair_6d', 'normal', 6, 400, 109)]:
        results[label], rows = canonical(world, rounds, reps, seed)
        print(label, json.dumps(results[label]))
        if label == 'harsh_9d':
            with open('podium_rows_eb.json', 'w') as f:
                json.dump(rows, f)
    for label, world, rounds in [('boyfriend_harsh_9d', 'laplace', 9),
                                 ('boyfriend_harsh_6d', 'laplace', 6),
                                 ('boyfriend_fair_9d', 'normal', 9)]:
        results[label] = boyfriend(world, rounds, 200, 113)
        print(label, json.dumps(results[label]))
    results['stress_harsh_9d'] = stress()
    print('stress_harsh_9d', json.dumps(results['stress_harsh_9d']))
    with open('results_canonical_eb.json', 'w') as f:
        json.dump(results, f, indent=2)
