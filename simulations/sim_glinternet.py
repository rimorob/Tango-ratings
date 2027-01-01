"""
glinternet-equivalent, implemented in numpy (no R / no sklearn here).
glinternet (Lim & Hastie): group-lasso for pairwise interactions with
strong hierarchy -- an interaction is only fitted after its main effects,
and interaction groups are penalised so most are exactly zero.

Our translation, per role (leaders rated by followers, and vice versa):
 Main effects: target skill a_j, rater severity s_i (fitted first, additive ALS).
 Interaction candidates: one per rater, delta_i = gamma_i - 1, where
   residual_ij = delta_i * a_j_hat   if rater = i, else 0.
 Each delta_i is a group of size 1, so group-lasso = lasso:
   min 0.5*||resid - D delta||^2 + lam * sum |delta_i|
 D[k,i] = a_j_hat for the rating in row k by rater i.
 Lambda chosen per replicate by 5-fold CV over ratings (not oracle).
 After delta is fitted, gamma_i = clip(1+delta_i, .3, 1.8), then re-estimate
 a,s given gamma (linear), and repeat the lasso step once (backfitting).
This is exactly the sparsity claim: most raters should have delta=0 (gamma=1),
free-gamma ALS instead estimates all 20 deltas with only ridge shrinkage.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_als
from sim_interaction import gen_gamma, est_interaction_als

def lasso_cd(D, y, lam, iters=200):
    n, p = D.shape
    delta = np.zeros(p)
    col_norm2 = np.sum(D**2, axis=0)
    col_norm2 = np.where(col_norm2 < 1e-9, 1.0, col_norm2)
    for _ in range(iters):
        maxchg = 0.0
        for j in range(p):
            resid = y - D @ delta + D[:, j] * delta[j]
            rho = D[:, j] @ resid
            new = np.sign(rho) * max(abs(rho) - lam, 0.0) / col_norm2[j]
            maxchg = max(maxchg, abs(new - delta[j]))
            delta[j] = new
        if maxchg < 1e-8:
            break
    return delta

def lasso_cv_lambda(D, y, lam_grid, seed=0):
    rng = np.random.default_rng(seed)
    n = len(y)
    folds = rng.permutation(n) % 5
    best_lam, best_mse = lam_grid[0], np.inf
    for lam in lam_grid:
        mses = []
        for f in range(5):
            te = folds == f; tr = ~te
            d = lasso_cd(D[tr], y[tr], lam)
            pred = D[te] @ d
            mses.append(np.mean((y[te] - pred) ** 2))
        mse = float(np.mean(mses))
        if mse < best_mse:
            best_mse, best_lam = mse, lam
    return best_lam, best_mse

def est_given_gamma(M, gamma, lam_a=2.0, lam_s=2.0, iters=50, damp=0.5):
    """Linear ALS for a,s given fixed gamma per rater: y-base = s_i + gamma_i*a_j."""
    base = float(np.nanmean(M)); Mc = M - base
    a, s = est_als(M)
    mask = ~np.isnan(M); Mc0 = np.where(mask, Mc, 0)
    g = np.asarray(gamma, float)
    for _ in range(iters):
        resid = Mc0 - s[:, None]
        num = np.nansum(np.where(mask, g[:, None] * resid, 0), axis=0)
        den = np.nansum(np.where(mask, g[:, None] ** 2, 0), axis=0) + lam_a
        new_a = num / den
        resid2 = Mc0 - g[:, None] * new_a[None, :]
        num2 = np.nansum(np.where(mask, resid2, 0), axis=1)
        den2 = mask.sum(axis=1) + lam_s
        new_s = num2 / den2; new_s = new_s - new_s.mean()
        a = damp * new_a + (1 - damp) * a
        s = damp * new_s + (1 - damp) * s
    return a, s

def est_glinternet_gamma(M, lam_grid=(0.5, 1, 2, 4, 8, 16, 32)):
    """Returns (a_final, gamma, n_nonzero, lam_chosen, delta)."""
    a, s = est_als(M)
    base = float(np.nanmean(M))
    gamma = np.ones(M.shape[0]); delta = np.zeros(M.shape[0]); lam_ch = None
    for _round in range(2):
        # build D, y from current a,s
        obs_r, obs_c = np.where(~np.isnan(M))
        y = M[obs_r, obs_c] - base - a[obs_c] - s[obs_r]
        D = np.zeros((len(y), M.shape[0]))
        for k, (i, j) in enumerate(zip(obs_r, obs_c)):
            D[k, i] = a[j]
        lam_ch, _ = lasso_cv_lambda(D, y, lam_grid)
        delta = lasso_cd(D, y, lam_ch)
        gamma = np.clip(1 + delta, 0.3, 1.8)
        a, s = est_given_gamma(M, gamma)
    return a, gamma, int(np.sum(np.abs(delta) > 1e-6)), lam_ch, delta

def run(R=150, rounds=6, gamma_sd=0.35, seed=11):
    rng = np.random.default_rng(seed)
    agg = {'additive': [], 'free_gamma_lam5': [], 'glinternet_lasso': []}
    gamma_rmse = {'free': [], 'lasso': []}
    nnz = []; lams = []
    for rep in range(R):
        data = gen_gamma(rng, rounds=rounds, gamma_sd=gamma_sd)
        for role, M, truth, gam_true in (
                ('L', arrays_for_role(data['edges'], 'L', 20, 20), data['Lo'], data['gam_F']),
                ('F', arrays_for_role(data['edges'], 'F', 20, 20), data['Fo'], data['gam_L'])):
            a_add, _ = est_als(M)
            agg['additive'].append(eval_est(truth, a_add))
            a_free, _, g_free = est_interaction_als(M, lam_g=5)
            agg['free_gamma_lam5'].append(eval_est(truth, a_free))
            gamma_rmse['free'].append(float(np.sqrt(np.mean((g_free - gam_true) ** 2))))
            a_las, g_las, k, lam_ch, _ = est_glinternet_gamma(M)
            agg['glinternet_lasso'].append(eval_est(truth, a_las))
            gamma_rmse['lasso'].append(float(np.sqrt(np.mean((g_las - gam_true) ** 2))))
            nnz.append(k); lams.append(lam_ch)
    out = {}
    for k, v in agg.items():
        out[k] = dict(spearman=float(np.mean([x['spearman'] for x in v])),
                      rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                      top5=float(np.mean([x['top5'] for x in v])),
                      top8=float(np.mean([x['top8'] for x in v])))
    out['_gamma_rmse'] = {k: float(np.mean(v)) for k, v in gamma_rmse.items()}
    out['_lasso_nnz_mean'] = float(np.mean(nnz))
    out['_lasso_nnz_median'] = float(np.median(nnz))
    out['_lasso_lambda_median'] = float(np.median(lams))
    return out

if __name__ == '__main__':
    for gamma_sd, rounds, R, seed in [(0.0, 6, 150, 11), (0.35, 6, 150, 11), (0.6, 6, 100, 13), (0.35, 10, 100, 12)]:
        print(f"\n=== gamma_sd={gamma_sd}, rounds={rounds}, R={R} ===", flush=True)
        s = run(R=R, rounds=rounds, gamma_sd=gamma_sd, seed=seed)
        print(json.dumps(s, indent=2), flush=True)
        with open(f'results_glinternet_g{gamma_sd}_r{rounds}.json', 'w') as f:
            json.dump(s, f, indent=2)
