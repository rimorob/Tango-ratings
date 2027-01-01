"""Is ridge doing anything? Is median polish + Huber as good?

Estimators:
  ridge_huber   current: Huber-weighted ALS, ridge lam=2, c=1.345
  huber_only    same with lam=0 (sum-to-zero constraints only)
  median_polish Tukey median polish (alternating row/col medians)
  polish_huber  median polish, then Huber-weighted median polish passes
Scenarios: clean, doting/evil boyfriend 10% in-field, 10% gross
outliers, unequal counts (25% of dances dropped) clean and doting.
Settings: harsh 9d, harsh 6d, fair 9d. 100 festivals, paired.
Metrics: Spearman; signed displacement for boyfriend scenarios.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est
from sim_trim import est_huber_als
from sim_boyfriend import gen
from sim_boyfriend2 import apply_scenario, ranks_desc
from sim_huber_c import gross_outliers


def _wmedian(vals, wts):
    idx = np.argsort(vals)
    v, w = vals[idx], wts[idx]
    cw = np.cumsum(w)
    return v[np.searchsorted(cw, 0.5 * cw[-1])]


def est_median_polish(M, iters=50, weights=None):
    base = np.nanmedian(M)
    R = M - base
    row = np.zeros(M.shape[0])
    col = np.zeros(M.shape[1])
    W = np.where(np.isnan(M), 0.0, 1.0) if weights is None else weights
    for _ in range(iters):
        delta = 0.0
        for i in range(M.shape[0]):
            m = ~np.isnan(R[i])
            if m.sum() == 0:
                continue
            med = _wmedian(R[i, m], W[i, m]) if weights is not None else np.median(R[i, m])
            R[i] -= med
            row[i] += med
            delta = max(delta, abs(med))
        for j in range(M.shape[1]):
            m = ~np.isnan(R[:, j])
            if m.sum() == 0:
                continue
            med = _wmedian(R[m, j], W[m, j]) if weights is not None else np.median(R[m, j])
            R[:, j] -= med
            col[j] += med
            delta = max(delta, abs(med))
        if delta < 1e-10:
            break
    return col, row, base, R


def est_polish_huber(M, c=1.345, passes=4):
    col, row, base, R = est_median_polish(M)
    for _ in range(passes):
        s = 1.4826 * np.nanmedian(np.abs(R - np.nanmedian(R))) + 1e-9
        W = np.minimum(1.0, c * s / np.maximum(np.abs(R), 1e-9))
        W = np.where(np.isnan(M), 0.0, W)
        col, row, base, R = est_median_polish(M, weights=W)
    return col


def drop_dances(rng, edges, frac=0.25):
    """Drop whole dances (both directions) to create unequal counts."""
    keep = []
    for k in range(0, len(edges), 2):
        if rng.random() >= frac:
            keep.extend(edges[k:k + 2])
    return keep


ESTIMATORS = {
    'ridge_huber': lambda M: est_huber_als(M, lam=2.0),
    'huber_only': lambda M: est_huber_als(M, lam=0.0),
    'median_polish': lambda M: est_median_polish(M)[0],
    'polish_huber': est_polish_huber,
}


def run(world, rounds, reps=100, seed=53):
    rng = np.random.default_rng(seed)
    scenarios = ['clean', 'doting_infield10', 'evil_infield10',
                 'outliers10', 'unequal_clean', 'unequal_doting']
    agg = {s: {m: [] for m in ESTIMATORS} for s in scenarios}
    disp = {s: {m: [] for m in ESTIMATORS} for s in scenarios}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, world)
        variants = {}
        variants['clean'] = (apply_scenario(rng, edges, 'clean', 0.0)[0], {'L': [], 'F': []})
        for scen, delta in [('doting_infield10', 3.5), ('evil_infield10', -3.5)]:
            e2, cells, boosted = apply_scenario(rng, edges, 'infield10', delta)
            variants[scen] = (e2, boosted)
        variants['outliers10'] = (gross_outliers(rng, edges), {'L': [], 'F': []})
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
                for m, fn in ESTIMATORS.items():
                    est = fn(M)
                    agg[scen][m].append(eval_est(truth, est)['spearman'])
                    er = ranks_desc(est)
                    for t in boosted[role]:
                        disp[scen][m].append(int(tr[t] - er[t]))
    out = {}
    for scen in scenarios:
        out[scen] = {m: dict(
            spearman=round(float(np.mean(agg[scen][m])), 4),
            displacement=round(float(np.mean(disp[scen][m])), 2) if disp[scen][m] else None)
            for m in ESTIMATORS}
    return out


if __name__ == '__main__':
    results = {}
    for label, world, rounds in [('harsh_9d', 'laplace', 9),
                                 ('harsh_6d', 'laplace', 6),
                                 ('fair_9d', 'normal', 9)]:
        results[label] = run(world, rounds)
        print(f'\n== {label} ==')
        for scen, row in results[label].items():
            print(scen, {m: row[m]['spearman'] for m in row},
                  'disp', {m: row[m]['displacement'] for m in row})
    with open('results_estimator.json', 'w') as f:
        json.dump(results, f, indent=2)
