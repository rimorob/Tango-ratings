"""Rater-bias spread sensitivity: Laplace-distributed bias.

Same generative model as sim.py, but rater bias (severity) is drawn from a
Laplace distribution instead of Normal(0, 0.4). Laplace has heavier tails,
so extreme raters (2+ points off) are common in a group of 20.
  b = 0.71 -> SD 1.0 ;  b = 1.00 -> SD 1.41
Compares plain average vs rater-centred vs ALS ridge vs ridge+Huber at
6 dances, 200 festivals, and reports the bias range actually produced.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_naive, est_rater_centered, est_als
from sim_trim import est_huber_als


def gen_laplace(rng, b, nL=20, nF=20, rounds=6):
    def make_skills(n):
        g = rng.normal(0, 1, n)
        spec = rng.normal(0, 1, (n, 3))
        skills = 0.75 * g[:, None] + 0.66 * spec
        return skills, skills.mean(axis=1)
    Ls, Lo = make_skills(nL)
    Fs, Fo = make_skills(nF)
    sev_L = rng.laplace(0, b, nL)
    sev_F = rng.laplace(0, b, nF)
    edges = []
    for r in range(rounds):
        perm = rng.permutation(nF)
        for li in range(nL):
            fi = int(perm[li])
            chem = rng.normal(0, 0.7)
            rLF = np.clip(5.5 + 0.8 * Fs[fi] + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3), 1, 10)
            rFL = np.clip(5.5 + 0.8 * Ls[li] + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3), 1, 10)
            edges.append(('L', li, 'F', fi, rLF.mean(), rLF))
            edges.append(('F', fi, 'L', li, rFL.mean(), rFL))
    return dict(Lo=Lo, Fo=Fo, sev_L=sev_L, sev_F=sev_F, edges=edges)


def bias_stats(rng, b, n=20, reps=2000):
    mx, rg, over2, cnt2 = [], [], [], []
    for _ in range(reps):
        s = rng.laplace(0, b, n)
        mx.append(np.max(np.abs(s)))
        rg.append(s.max() - s.min())
        cnt2.append(int(np.sum(np.abs(s) > 2)))
        over2.append(np.max(np.abs(s)) > 2)
    return dict(mean_max_abs=round(float(np.mean(mx)), 2),
                mean_range=round(float(np.mean(rg)), 2),
                p_any_over_2=round(float(np.mean(over2)), 3),
                mean_count_over_2=round(float(np.mean(cnt2)), 2))


if __name__ == '__main__':
    out = {}
    for b in (0.71, 1.0):
        rng = np.random.default_rng(0)
        out[f'b={b}'] = {'bias': bias_stats(rng, b)}
        rng = np.random.default_rng(7)
        rows = {'naive': [], 'centred': [], 'als': [], 'huber': []}
        for rep in range(200):
            d = gen_laplace(rng, b)
            for M, truth in ((arrays_for_role(d['edges'], 'L', 20, 20), d['Lo']),
                             (arrays_for_role(d['edges'], 'F', 20, 20), d['Fo'])):
                rows['naive'].append(eval_est(truth, est_naive(M)))
                rows['centred'].append(eval_est(truth, est_rater_centered(M)))
                rows['als'].append(eval_est(truth, est_als(M)[0]))
                rows['huber'].append(eval_est(truth, est_huber_als(M)))
        out[f'b={b}']['spearman'] = {k: round(float(np.mean([x['spearman'] for x in v])), 3)
                                     for k, v in rows.items()}
        out[f'b={b}']['top5'] = {k: round(float(np.mean([x['top5'] for x in v])), 2)
                                 for k, v in rows.items()}
        print(f'b={b}', json.dumps(out[f'b={b}'], indent=2))
    with open('results_laplace_bias.json', 'w') as f:
        json.dump(out, f, indent=2)
