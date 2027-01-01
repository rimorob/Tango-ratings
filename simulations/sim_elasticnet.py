"""
Elastic net for delta_i = gamma_i - 1.
Objective: 0.5*||resid - D delta||^2 + lam*alpha*||delta||_1
           + lam*(1-alpha)/2 * ||delta||_2^2
alpha=1 is lasso (previous run), alpha=0 is ridge.
Note D columns are disjoint by construction (each rating belongs to
exactly one rater), so D^T D is diagonal and predictors are orthogonal;
elastic net's grouping advantage over lasso cannot appear here, it can
only interpolate between lasso's hard thresholding and ridge's smooth
shrinkage. Implemented by coordinate descent in numpy, lambda by 5-fold CV.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_als
from sim_interaction import gen_gamma, est_interaction_als
from sim_glinternet import est_given_gamma, est_glinternet_gamma

def enet_cd(D, y, lam, alpha, iters=200):
    n, p = D.shape
    delta = np.zeros(p)
    col2 = np.sum(D**2, axis=0)
    col2 = np.where(col2 < 1e-9, 1.0, col2)
    for _ in range(iters):
        maxchg = 0.0
        for j in range(p):
            resid = y - D @ delta + D[:, j] * delta[j]
            rho = D[:, j] @ resid
            thr = lam * alpha
            new = np.sign(rho) * max(abs(rho) - thr, 0.0) / (col2[j] + lam * (1 - alpha))
            maxchg = max(maxchg, abs(new - delta[j]))
            delta[j] = new
        if maxchg < 1e-8:
            break
    return delta

def enet_cv_lambda(D, y, alpha, lam_grid, seed=0):
    rng = np.random.default_rng(seed)
    folds = rng.permutation(len(y)) % 5
    best_lam, best_mse = lam_grid[0], np.inf
    for lam in lam_grid:
        mses = []
        for f in range(5):
            te = folds == f; tr = ~te
            d = enet_cd(D[tr], y[tr], lam, alpha)
            mses.append(np.mean((y[te] - D[te] @ d) ** 2))
        mse = float(np.mean(mses))
        if mse < best_mse:
            best_mse, best_lam = mse, lam
    return best_lam

def est_enet_gamma(M, alpha=0.5, lam_grid=(0.5, 1, 2, 4, 8, 16, 32)):
    a, s = est_als(M)
    base = float(np.nanmean(M))
    gamma = np.ones(M.shape[0]); delta = np.zeros(M.shape[0]); lam_ch = None
    for _ in range(2):
        obs_r, obs_c = np.where(~np.isnan(M))
        y = M[obs_r, obs_c] - base - a[obs_c] - s[obs_r]
        D = np.zeros((len(y), M.shape[0]))
        for k, (i, j) in enumerate(zip(obs_r, obs_c)):
            D[k, i] = a[j]
        lam_ch = enet_cv_lambda(D, y, alpha, lam_grid)
        delta = enet_cd(D, y, lam_ch, alpha)
        gamma = np.clip(1 + delta, 0.3, 1.8)
        a, s = est_given_gamma(M, gamma)
    return a, gamma, int(np.sum(np.abs(delta) > 1e-6)), lam_ch

def run(R=150, rounds=6, gamma_sd=0.35, seed=11, alphas=(0.5,)):
    rng = np.random.default_rng(seed)
    agg = {'additive': [], 'free_ridge': [], 'lasso': []}
    for al in alphas:
        agg[f'enet_a{al}'] = []
    grm = {'free': [], 'lasso': []}
    for al in alphas:
        grm[f'enet_a{al}'] = []
    nnz = {f'enet_a{al}': [] for al in alphas}
    for rep in range(R):
        data = gen_gamma(rng, rounds=rounds, gamma_sd=gamma_sd)
        for M, truth, gt in ((arrays_for_role(data['edges'], 'L', 20, 20), data['Lo'], data['gam_F']),
                             (arrays_for_role(data['edges'], 'F', 20, 20), data['Fo'], data['gam_L'])):
            a, _ = est_als(M); agg['additive'].append(eval_est(truth, a))
            af, _, gf = est_interaction_als(M, lam_g=5); agg['free_ridge'].append(eval_est(truth, af)); grm['free'].append(float(np.sqrt(np.mean((gf - gt) ** 2))))
            al, gl, k, lam, _ = est_glinternet_gamma(M); agg['lasso'].append(eval_est(truth, al)); grm['lasso'].append(float(np.sqrt(np.mean((gl - gt) ** 2))))
            for alpha in alphas:
                ae, ge, ke, _ = est_enet_gamma(M, alpha=alpha)
                agg[f'enet_a{alpha}'].append(eval_est(truth, ae))
                grm[f'enet_a{alpha}'].append(float(np.sqrt(np.mean((ge - gt) ** 2))))
                nnz[f'enet_a{alpha}'].append(ke)
    out = {}
    for k, v in agg.items():
        out[k] = dict(spearman=float(np.mean([x['spearman'] for x in v])),
                      rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                      top5=float(np.mean([x['top5'] for x in v])))
    out['gamma_rmse'] = {k: float(np.mean(v)) for k, v in grm.items()}
    out['nnz_mean'] = {k: float(np.mean(v)) for k, v in nnz.items()}
    return out

if __name__ == '__main__':
    for gamma_sd, rounds, R, seed in [(0.0, 6, 100, 11), (0.35, 6, 150, 11), (0.6, 6, 100, 13)]:
        print(f"\n=== gamma_sd={gamma_sd}, rounds={rounds} ===", flush=True)
        s = run(R=R, rounds=rounds, gamma_sd=gamma_sd, seed=seed, alphas=(0.5,))
        print(json.dumps(s, indent=2), flush=True)
        with open(f'results_enet_g{gamma_sd}_r{rounds}.json', 'w') as f:
            json.dump(s, f, indent=2)
    # sparse truth, reuse sim_sparse generation by importing its function? quick inline: use gen_gamma with gamma_sd 0.35 as dense control already done; sparse run in separate file if needed
