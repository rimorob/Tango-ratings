"""Can lambda be estimated from the festival's own scores?

Empirical Bayes: lam = sigma2_noise / tau2_effect, separately for
skill and bias. Estimate variance components by EM for the crossed
random-effects model (Gaussian), then fit Huber ALS with the
estimated lambdas. Compare against fixed EB pair (1.3, 0.3) and
single lam=0.25, harsh and fair worlds, 9 dances, clean.
True EB values: harsh (1.27, 0.27); fair (1.27, 2.10).
"""
import numpy as np, json, warnings
from sim import arrays_for_role, eval_est
from sim_trim import est_huber_als
from sim_boyfriend import gen
from sim_boyfriend2 import apply_scenario

warnings.filterwarnings('ignore')


def em_variance_components(M, iters=60):
    """EM for y = mu + theta_target + s_rater + eps, crossed RE."""
    ri, ti = np.where(~np.isnan(M))
    y = M[ri, ti]
    n_r, n_t = M.shape
    N = len(y)
    mu = y.mean()
    tau2_t, tau2_s, sig2 = 0.45, 1.0, 0.57
    # design cross-products (fixed)
    ZtZ = np.zeros((n_t + n_r, n_t + n_r))
    for a, b in zip(ti, ri):
        ZtZ[a, a] += 1
        ZtZ[n_t + b, n_t + b] += 1
        ZtZ[a, n_t + b] += 1
        ZtZ[n_t + b, a] += 1
    for _ in range(iters):
        P = ZtZ / sig2
        P[np.diag_indices(n_t)] += 1.0 / tau2_t
        P[n_t + np.arange(n_r), n_t + np.arange(n_r)] += 1.0 / tau2_s
        rhs = np.zeros(n_t + n_r)
        np.add.at(rhs, ti, (y - mu) / sig2)
        np.add.at(rhs, n_t + ri, (y - mu) / sig2)
        Sigma = np.linalg.inv(P)
        u = Sigma @ rhs
        theta, s = u[:n_t], u[n_t:]
        resid = y - mu - theta[ti] - s[ri]
        mu = mu + resid.mean()
        tau2_t = (theta @ theta + np.trace(Sigma[:n_t, :n_t])) / n_t
        tau2_s = (s @ s + np.trace(Sigma[n_t:, n_t:])) / n_r
        tr = (np.sum(np.diag(Sigma)[ti]) + np.sum(np.diag(Sigma)[n_t + ri])
              + 2 * np.sum(Sigma[ti, n_t + ri]))
        sig2 = (resid @ resid + tr) / N
    return sig2, tau2_t, tau2_s


def adaptive(M):
    sig2, tau2_t, tau2_s = em_variance_components(M)
    lam_t, lam_s = sig2 / tau2_t, sig2 / tau2_s
    return est_huber_als(M, lam_t=lam_t, lam_s=lam_s), lam_t, lam_s


def run(world, reps=100, seed=139):
    rng = np.random.default_rng(seed)
    agg = {m: [] for m in ('adaptive', 'fixed_EB', 'single_0.25')}
    lams = []
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, 9, world)
        e2 = apply_scenario(rng, edges, 'clean', 0.0)[0]
        for role, truth in (('L', Lo), ('F', Fo)):
            M = arrays_for_role(e2, role, 20, 20)
            est, lam_t, lam_s = adaptive(M)
            lams.append((lam_t, lam_s))
            agg['adaptive'].append(eval_est(truth, est)['spearman'])
            agg['fixed_EB'].append(eval_est(
                truth, est_huber_als(M, lam_t=1.3, lam_s=0.3))['spearman'])
            agg['single_0.25'].append(eval_est(
                truth, est_huber_als(M, lam=0.25))['spearman'])
    lams = np.array(lams)
    return dict(
        spearman={m: round(float(np.mean(v)), 4) for m, v in agg.items()},
        lam_skill_mean=round(float(lams[:, 0].mean()), 2),
        lam_skill_sd=round(float(lams[:, 0].std()), 2),
        lam_bias_mean=round(float(lams[:, 1].mean()), 2),
        lam_bias_sd=round(float(lams[:, 1].std()), 2))


if __name__ == '__main__':
    results = {}
    for label, world in [('harsh_9d', 'laplace'), ('fair_9d', 'normal')]:
        results[label] = run(world)
        print(label, json.dumps(results[label]))
    with open('results_eb_estimate.json', 'w') as f:
        json.dump(results, f, indent=2)
