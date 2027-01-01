"""The shipped estimator: a numpy copy of ../estimator.js (keep the two in step).

Shrinkage strengths are estimated from the scores themselves (EM variance
components), then Huber-weighted alternating sweeps fit skill and rater bias.
"""
import numpy as np


def _cells(M):
    rater, dancer = np.where(~np.isnan(M))
    raters, r = np.unique(rater, return_inverse=True)
    dancers, t = np.unique(dancer, return_inverse=True)
    return r, t, M[rater, dancer], len(raters), len(dancers), dancers


def variance_components(r, t, y, n_r, n_t):
    n = n_t + n_r
    design = np.zeros((len(y), n))
    design[np.arange(len(y)), t] = 1
    design[np.arange(len(y)), n_t + r] = 1
    gram = design.T @ design
    mu, tau_t, tau_s, sig = y.mean(), 0.45, 1.0, 0.57
    for _ in range(60):
        P = gram / sig
        P[np.diag_indices(n)] += np.r_[np.full(n_t, 1 / tau_t), np.full(n_r, 1 / tau_s)]
        S = np.linalg.inv(P)
        u = S @ (design.T @ (y - mu)) / sig
        resid = y - mu - u[t] - u[n_t + r]
        mu += resid.mean()
        second = u * u + np.diag(S)
        tau_t = max(second[:n_t].mean(), 1e-8)
        tau_s = max(second[n_t:].mean(), 1e-8)
        trace = np.sum(np.diag(S)[t] + np.diag(S)[n_t + r] + 2 * S[t, n_t + r])
        sig = max((resid @ resid + trace) / len(y), 1e-8)
    return sig / tau_t, sig / tau_s


def huber_fit(r, t, y, n_r, n_t, lam_t, lam_s, c=1.345, damp=0.5):
    base = y.mean()
    skill, bias = np.zeros(n_t), np.zeros(n_r)

    def sweep(w, times):
        nonlocal skill, bias
        den_t = np.bincount(t, w, n_t) + lam_t
        den_s = np.bincount(r, w, n_r) + lam_s
        for _ in range(times):
            nt = np.bincount(t, w * (y - base - bias[r]), n_t) / den_t
            ns = np.bincount(r, w * (y - base - nt[t]), n_r) / den_s
            ns -= ns.mean()
            skill = damp * nt + (1 - damp) * skill
            bias = damp * ns + (1 - damp) * bias

    sweep(np.ones(len(y)), 50)
    for _ in range(8):
        resid = y - base - bias[r] - skill[t]
        scale = 1.4826 * np.median(np.abs(resid - np.median(resid))) + 1e-9
        sweep(np.minimum(1.0, c * scale / np.maximum(np.abs(resid), 1e-9)), 30)
    return skill, bias, base


def adopted(M, lambdas=None, report=None):
    """M: raters x dancers, NaN = no dance. Returns a ranking score per dancer
    (NaN for a dancer nobody scored). report, if given, collects the lambdas."""
    r, t, y, n_r, n_t, dancers = _cells(M)
    lam_t, lam_s = lambdas or variance_components(r, t, y, n_r, n_t)
    if report is not None:
        report.append((lam_t, lam_s))
    skill, _, base = huber_fit(r, t, y, n_r, n_t, lam_t, lam_s)
    out = np.full(M.shape[1], np.nan)
    out[dancers] = base + skill
    return out
