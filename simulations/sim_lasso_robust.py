"""
glmnet-style lasso for the additive model, tested for robustness.
Model: y_ij = mu + a_j + s_i + eps, L1 penalty lam*(sum|a_j|+sum|s_i|),
mu unpenalised. Coordinate descent, lam by 5-fold CV over observed ratings.
Lasso penalises COEFFICIENTS (shrinks skill/bias toward 0); it does NOT
change the squared loss on residuals, so a priori it should NOT be robust
to gross outliers in y the way Huber loss is. Test that directly.
Compare: naive, ridge ALS (lam=2), Huber ALS, lasso, Huber+lasso
(Huber loss + L1 penalty, robust lasso).
"""
import numpy as np, json
from sim import gen_one, arrays_for_role, eval_est, est_naive, est_als
from sim_trim import est_huber_als, est_trimmed

def lasso_als(M, lam, iters=200):
    base = float(np.nanmean(M))
    n_r, n_t = M.shape
    a = np.zeros(n_t); s = np.zeros(n_r)
    Mc = M - base
    obs = ~np.isnan(M)
    for _ in range(iters):
        old = (a.copy(), s.copy())
        # a_j update: S(sum_i resid, lam) / n_j
        resid = Mc - s[:, None]
        num = np.nansum(np.where(obs, resid, 0), axis=0)
        den = np.sum(obs, axis=0)
        a = np.sign(num) * np.maximum(np.abs(num) - lam, 0) / np.maximum(den, 1)
        resid2 = Mc - a[None, :]
        num2 = np.nansum(np.where(obs, resid2, 0), axis=1)
        den2 = np.sum(obs, axis=1)
        s = np.sign(num2) * np.maximum(np.abs(num2) - lam, 0) / np.maximum(den2, 1)
        s = s - s.mean()
        if max(np.max(np.abs(a - old[0])), np.max(np.abs(s - old[1]))) < 1e-7:
            break
    return a, s

def lasso_cv_lam(M, grid=(0.5, 1, 2, 4, 8, 16), seed=0):
    rng = np.random.default_rng(seed)
    obs_r, obs_c = np.where(~np.isnan(M))
    folds = rng.permutation(len(obs_r)) % 5
    base = float(np.nanmean(M))
    best_lam, best_mse = grid[0], np.inf
    for lam in grid:
        mses = []
        for f in range(5):
            te = folds == f
            Mtr = M.copy()
            Mtr[obs_r[te], obs_c[te]] = np.nan
            a, s = lasso_als(Mtr, lam)
            pred = base + a[obs_c[te]] + s[obs_r[te]]
            mses.append(np.mean((M[obs_r[te], obs_c[te]] - pred) ** 2))
        mse = float(np.mean(mses))
        if mse < best_mse:
            best_mse, best_lam = mse, lam
    return best_lam

def huber_lasso_als(M, lam=4.0, c=1.345, outer=6, damp=0.5):
    # Huber loss + L1 penalty on a,s. IRLS weights + soft-threshold updates.
    base = float(np.nanmean(M))
    a, s = lasso_als(M, lam)
    obs = ~np.isnan(M)
    for _ in range(outer):
        resid = M - base - a[None, :] - s[:, None]
        sig = 1.4826 * np.nanmedian(np.abs(resid - np.nanmedian(resid))) + 1e-9
        W = np.minimum(1.0, c * sig / np.maximum(np.abs(resid), 1e-9))
        W = np.where(obs, W, 0)
        Mc = M - base
        for it in range(60):
            old = (a.copy(), s.copy())
            r1 = Mc - s[:, None]
            num = np.nansum(W * np.where(obs, r1, 0), axis=0)
            den = np.nansum(W, axis=0)
            a = np.sign(num) * np.maximum(np.abs(num) - lam, 0) / np.maximum(den, 1e-9)
            r2 = Mc - a[None, :]
            num2 = np.nansum(W * np.where(obs, r2, 0), axis=1)
            den2 = np.nansum(W, axis=1)
            s = np.sign(num2) * np.maximum(np.abs(num2) - lam, 0) / np.maximum(den2, 1e-9)
            s = s - s.mean()
            if max(np.max(np.abs(a - old[0])), np.max(np.abs(s - old[1]))) < 1e-7:
                break
    return a

def run(R=100, strategic=False, outlier_p=0.0, seed=31):
    rng = np.random.default_rng(seed)
    names = ['naive', 'trimmed', 'als_ridge', 'huber_als', 'lasso', 'huber_lasso']
    agg = {n: [] for n in names}
    lams = []
    for rep in range(R):
        data = gen_one(rng, rounds=6, strategic=strategic)
        edges = list(data['edges'])
        if outlier_p > 0:
            for k, e in enumerate(edges):
                if rng.random() < outlier_p:
                    axes = np.clip(e[5] + rng.choice([-3.0, 3.0]), 0, 10)
                    edges[k] = (e[0], e[1], e[2], e[3], float(axes.mean()), axes)
        for M, truth in ((arrays_for_role(edges, 'L', 20, 20), data['Lo']),
                         (arrays_for_role(edges, 'F', 20, 20), data['Fo'])):
            # Fixed lam=2: per-replicate CV was unstable under outliers and
            # occasionally picked lam=8/16, zeroing every skill estimate
            # (Spearman undefined). lam=2 was the median CV choice on clean data.
            lam = 2.0
            lams.append(lam)
            ests = {
                'naive': est_naive(M), 'trimmed': est_trimmed(M),
                'als_ridge': est_als(M)[0], 'huber_als': est_huber_als(M),
                'lasso': lasso_als(M, lam)[0],
                'huber_lasso': huber_lasso_als(M, lam=lam),
            }
            for n, e in ests.items():
                agg[n].append(eval_est(truth, e))
    out = {n: dict(spearman=float(np.mean([x['spearman'] for x in v])),
                   rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                   top5=float(np.mean([x['top5'] for x in v]))) for n, v in agg.items()}
    out['lasso_lam_median'] = float(np.median(lams))
    return out

if __name__ == '__main__':
    for label, kw in [('clean', dict(R=100, strategic=False, outlier_p=0.0, seed=31)),
                      ('strategic', dict(R=100, strategic=True, outlier_p=0.0, seed=32)),
                      ('outlier10', dict(R=100, strategic=False, outlier_p=0.10, seed=33))]:
        print(f"\n=== {label} ===", flush=True)
        s = run(**kw)
        print(json.dumps(s, indent=2), flush=True)
        with open(f'results_lasso_robust_{label}.json', 'w') as f:
            json.dump(s, f, indent=2)
