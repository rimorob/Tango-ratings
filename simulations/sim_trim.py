"""
Trimmed mean vs Huber-robust vs ridge ALS.
Estimators per role matrix M (rater x target, ~6 obs/target):
- naive mean, median
- trimmed: drop min and max per target, mean of remaining 4
- winsorised: clip each target's ratings to its 2nd smallest / 2nd largest
- huber_mean: Huber M-estimator per target, no severity correction
- als_ridge: est_als lam=2 (canonical)
- huber_als: cell-weighted ALS, Huber weights on residuals, ridge lam=2
Scenarios: clean, strategic (-2 downvote, as in sim.py), outlier 10% of
ratings shifted by +-3 (gross errors / mis-taps).
"""
import numpy as np, json
from sim import gen_one, arrays_for_role, eval_est, est_naive, est_median, est_als, zscore

def est_trimmed(M):
    out = np.zeros(M.shape[1])
    for j in range(M.shape[1]):
        v = M[:, j][~np.isnan(M[:, j])]
        v = np.sort(v)
        out[j] = v[1:-1].mean() if len(v) > 2 else v.mean()
    return out

def est_winsor(M):
    out = np.zeros(M.shape[1])
    for j in range(M.shape[1]):
        v = M[:, j][~np.isnan(M[:, j])]
        lo, hi = np.sort(v)[1], np.sort(v)[-2]
        out[j] = np.clip(v, lo, hi).mean()
    return out

def huber_mean_1d(v, c=1.345, iters=20):
    mu = np.median(v)
    for _ in range(iters):
        r = v - mu
        s = 1.4826 * np.median(np.abs(r)) + 1e-9
        w = np.minimum(1.0, c * s / np.maximum(np.abs(r), 1e-9))
        new = np.sum(w * v) / np.sum(w)
        if abs(new - mu) < 1e-8:
            mu = new; break
        mu = new
    return mu

def est_huber_mean(M):
    return np.array([huber_mean_1d(M[:, j][~np.isnan(M[:, j])]) for j in range(M.shape[1])])

def est_huber_als(M, lam=2.0, c=1.345, outer=8, damp=0.5, lam_t=None, lam_s=None, init=None):
    lam_t = lam if lam_t is None else lam_t
    lam_s = lam if lam_s is None else lam_s
    base = float(np.nanmean(M))
    if init is not None:
        target, sev = init[0].copy(), init[1].copy()
    else:
        target, sev = est_als(M, lam=lam)
    n_r, n_t = M.shape
    for _ in range(outer):
        resid = M - base - target[None, :] - sev[:, None]
        s = 1.4826 * np.nanmedian(np.abs(resid - np.nanmedian(resid))) + 1e-9
        W = np.minimum(1.0, c * s / np.maximum(np.abs(resid), 1e-9))
        W = np.where(np.isnan(M), 0, W)
        Mc = M - base
        t, sv = target.copy(), sev.copy()
        for it in range(30):
            r1 = Mc - sv[:, None]
            num = np.nansum(W * np.where(np.isnan(M), 0, r1), axis=0)
            den = np.nansum(W, axis=0) + lam_t
            nt = num / den
            r2 = Mc - nt[None, :]
            num2 = np.nansum(W * np.where(np.isnan(M), 0, r2), axis=1)
            den2 = np.nansum(W, axis=1) + lam_s
            ns = num2 / den2
            ns = ns - ns.mean()
            t = damp * nt + (1 - damp) * t
            sv = damp * ns + (1 - damp) * sv
        target, sev = t, sv
    return target

def als_track(M, lam=2.0, damp=0.5, iters=50):
    """Return per-iteration max |change| in z-scored target estimate."""
    base = float(np.nanmean(M))
    n_r, n_t = M.shape
    target = np.zeros(n_t); sev = np.zeros(n_r)
    Mc = M - base
    hist = []
    prev_z = zscore(target)
    for it in range(iters):
        resid = Mc - sev[:, None]
        num = np.nansum(np.where(np.isnan(M), 0, resid), axis=0)
        den = np.sum(~np.isnan(M), axis=0) + lam
        nt = num / den
        resid2 = Mc - nt[None, :]
        num2 = np.nansum(np.where(np.isnan(M), 0, resid2), axis=1)
        den2 = np.sum(~np.isnan(M), axis=1) + lam
        ns = num2 / den2; ns = ns - ns.mean()
        target = damp * nt + (1 - damp) * target
        sev = damp * ns + (1 - damp) * sev
        z = zscore(target)
        hist.append(float(np.max(np.abs(z - prev_z))))
        prev_z = z
    return hist

def run(R=150, strategic=False, outlier_p=0.0, seed=21):
    rng = np.random.default_rng(seed)
    names = ['naive', 'median', 'trimmed', 'winsor', 'huber_mean', 'als_ridge', 'huber_als']
    agg = {n: [] for n in names}
    track = []
    for rep in range(R):
        data = gen_one(rng, rounds=6, strategic=strategic)
        edges = data['edges']
        if outlier_p > 0:
            edges = list(edges)
            for k, e in enumerate(edges):
                if rng.random() < outlier_p:
                    shift = rng.choice([-3.0, 3.0])
                    axes = np.clip(e[5] + shift, 1, 10)
                    edges[k] = (e[0], e[1], e[2], e[3], float(axes.mean()), axes)
            data = dict(data, edges=edges)
        for M, truth in ((arrays_for_role(edges, 'L', 20, 20), data['Lo']),
                         (arrays_for_role(edges, 'F', 20, 20), data['Fo'])):
            ests = {
                'naive': est_naive(M), 'median': est_median(M),
                'trimmed': est_trimmed(M), 'winsor': est_winsor(M),
                'huber_mean': est_huber_mean(M),
                'als_ridge': est_als(M)[0], 'huber_als': est_huber_als(M),
            }
            for n, e in ests.items():
                agg[n].append(eval_est(truth, e))
            if rep < 20:
                track.append(als_track(M))
    out = {n: dict(spearman=float(np.mean([x['spearman'] for x in v])),
                   rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                   top5=float(np.mean([x['top5'] for x in v]))) for n, v in agg.items()}
    # convergence: mean max-change per iteration over first 20 reps x 2 roles
    th = np.mean(track, axis=0)
    out['als_max_change'] = [float(x) for x in th[:15]]
    out['als_iter_lt_0.01'] = int(np.argmax(th < 0.01) + 1) if np.any(th < 0.01) else None
    out['als_iter_lt_0.001'] = int(np.argmax(th < 0.001) + 1) if np.any(th < 0.001) else None
    return out

if __name__ == '__main__':
    for label, kw in [('clean', dict(R=150, strategic=False, outlier_p=0.0, seed=21)),
                      ('strategic', dict(R=100, strategic=True, outlier_p=0.0, seed=22)),
                      ('outlier10', dict(R=100, strategic=False, outlier_p=0.10, seed=23))]:
        print(f"\n=== {label} ===", flush=True)
        s = run(**kw)
        print(json.dumps(s, indent=2), flush=True)
        with open(f'results_trim_{label}.json', 'w') as f:
            json.dump(s, f, indent=2)
