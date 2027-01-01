"""
Verification of the external audit (Claude) against our own calibration.
1. Podium/winner accuracy + canonical numbers with SEs, 6 / 9 dances / two-stage.
2. Real cheating: mutual inflation (+2 both ways on 20% of dances),
   pre-existing couples (+1.5 when paired), halo (+0.5 to 3 well-known dancers).
   Plus a pair-drop rule: drop both directions of a dance when both scores
   are >= 1.5 above each dancer's median score from others.
3. Strong-noise world: does accuracy weighting win when skilled raters are
   MUCH less noisy? noise sd = 0.5*exp(-k*skill), k=0.8 strong, k=0.4 weak.
   Estimators: additive, reliability (residual-variance weights),
   prestige mild, tied accuracy weighting w_i = exp(2*delta*z_i) with delta
   chosen by grid search on in-sample weighted SSE, oracle weights 1/sd^2.
"""
import numpy as np, json
from sim import (gen_one, arrays_for_role, eval_est, est_als, est_rater_centered,
                 zscore, spear, topk_overlap)
from sim_trim import est_huber_als
from sim_multistage import extra_edges
from sim_rater_skill import gen_skill_world

def podium_stats(truth, est):
    t_order = np.argsort(-truth); e_order = np.argsort(-est)
    return dict(
        winner=int(t_order[0] == e_order[0]),
        podium_exact=int(np.array_equal(t_order[:3], e_order[:3])),
        podium_set=int(len(set(t_order[:3]) & set(e_order[:3])) == 3),
        best_in_top3=int(t_order[0] in set(e_order[:3])),
        top5=int(topk_overlap(truth, est, 5)),
        spearman=float(spear(truth, est)),
    )

def agg_stats(rows):
    n = len(rows)
    out = {}
    for k in rows[0]:
        v = np.array([r[k] for r in rows], float)
        out[k] = dict(mean=float(v.mean()), se=float(v.std(ddof=1) / np.sqrt(n)), n=n)
    return out

def run_podium(R6=400, R9=200, RTS=200, seed=61):
    rng = np.random.default_rng(seed)
    res = {}
    # 6 dances
    for label, rounds, R in (('6_dances', 6, R6), ('9_dances', 9, R9)):
        rows_als, rows_hub = [], []
        for rep in range(R):
            d = gen_one(rng, rounds=rounds)
            for M, truth in ((arrays_for_role(d['edges'], 'L', 20, 20), d['Lo']),
                             (arrays_for_role(d['edges'], 'F', 20, 20), d['Fo'])):
                rows_als.append(podium_stats(truth, est_als(M)[0]))
                rows_hub.append(podium_stats(truth, est_huber_als(M)))
        res[label] = dict(als=agg_stats(rows_als), huber=agg_stats(rows_hub))
    # two-stage K10 E3
    rows_als, rows_hub = [], []
    for rep in range(RTS):
        d = gen_one(rng, rounds=6)
        ML = arrays_for_role(d['edges'], 'L', 20, 20); MF = arrays_for_role(d['edges'], 'F', 20, 20)
        topL = np.argsort(-est_als(ML)[0])[:10]; topF = np.argsort(-est_als(MF)[0])[:10]
        edges2 = list(d['edges']) + extra_edges(rng, d, topL, topF, extra_rounds=3)
        for M, truth in ((arrays_for_role(edges2, 'L', 20, 20), d['Lo']),
                         (arrays_for_role(edges2, 'F', 20, 20), d['Fo'])):
            rows_als.append(podium_stats(truth, est_als(M)[0]))
            rows_hub.append(podium_stats(truth, est_huber_als(M)))
    res['two_stage_K10_E3'] = dict(als=agg_stats(rows_als), huber=agg_stats(rows_hub))
    return res

# ---- collusion ----
def run_collusion(R=200, seed=71):
    rng = np.random.default_rng(seed)
    # scenarios: clean, mutual20 (+2 both ways on 20% of dances),
    # couples (+1.5 when 3 fixed couples meet), halo (+0.5 to 3 best-known)
    def transform_edges(d, mode):
        edges = []
        pairs = d['pairings']  # rounds x nL
        # fixed couples: 3 leader-follower pairs
        couples = [(0, 0), (5, 7), (11, 13)]
        halo_targets_L = set(np.argsort(-d['Lo'])[:3].tolist())
        halo_targets_F = set(np.argsort(-d['Fo'])[:3].tolist())
        # mutual: choose 20% of (round, leader) dances at random
        mutual = set()
        if mode == 'mutual20':
            idx = [(r, li) for r in range(6) for li in range(20)]
            chosen = rng.choice(len(idx), size=int(0.2 * len(idx)), replace=False)
            mutual = {idx[c] for c in chosen}
        for r in range(6):
            for li in range(20):
                fi = int(pairs[r, li])
                eLF = d['edges'][2 * (r * 20 + li)]
                eFL = d['edges'][2 * (r * 20 + li) + 1]
                lf = np.array(eLF[5], float); fl = np.array(eFL[5], float)
                if mode == 'mutual20' and (r, li) in mutual:
                    lf = np.clip(lf + 2.0, 0, 10); fl = np.clip(fl + 2.0, 0, 10)
                if mode == 'couples' and (li, fi) in couples:
                    lf = np.clip(lf + 1.5, 0, 10); fl = np.clip(fl + 1.5, 0, 10)
                if mode == 'halo':
                    if fi in halo_targets_F: lf = np.clip(lf + 0.5, 0, 10)
                    if li in halo_targets_L: fl = np.clip(fl + 0.5, 0, 10)
                edges.append(('L', li, 'F', fi, float(lf.mean()), lf))
                edges.append(('F', fi, 'L', li, float(fl.mean()), fl))
        return edges

    def pair_drop(M):
        # drop cell (rater i, target j) when M[i,j] >= median of target j's other
        # scores + 1.5 AND the reverse cell (j as rater, i as target) is also high.
        # Here M is one role's matrix; the reverse matrix is passed via closure
        # in the caller, so this version works on a pair of matrices.
        return M

    out = {}
    for mode in ('clean', 'mutual20', 'couples', 'halo'):
        rows = {'als': [], 'huber': [], 'als_pairdrop': [], 'huber_pairdrop': []}
        for rep in range(R):
            d = gen_one(rng, rounds=6)
            edges = transform_edges(d, mode)
            ML = arrays_for_role(edges, 'L', 20, 20); MF = arrays_for_role(edges, 'F', 20, 20)
            # pair-drop: for each dance pair (li,fi) that actually danced, if both
            # directions are >= 1.5 above each dancer's median received score, drop both.
            MLd, MFd = ML.copy(), MF.copy()
            for li in range(20):
                for fi in range(20):
                    if np.isnan(ML[fi, li]) or np.isnan(MF[li, fi]):
                        continue
                    # ML[fi, li] = follower fi rates leader li; MF[li, fi] = leader li rates follower fi
                    med_L = np.nanmedian(ML[:, li]); med_F = np.nanmedian(MF[:, fi])
                    if ML[fi, li] >= med_L + 1.5 and MF[li, fi] >= med_F + 1.5:
                        MLd[fi, li] = np.nan; MFd[li, fi] = np.nan
            for M, Md, truth in ((ML, MLd, d['Lo']), (MF, MFd, d['Fo'])):
                rows['als'].append(eval_est(truth, est_als(M)[0]))
                rows['huber'].append(eval_est(truth, est_huber_als(M)))
                rows['als_pairdrop'].append(eval_est(truth, est_als(Md)[0]))
                rows['huber_pairdrop'].append(eval_est(truth, est_huber_als(Md)))
        out[mode] = {k: dict(spearman=float(np.mean([x['spearman'] for x in v])),
                             top5=float(np.mean([x['top5'] for x in v]))) for k, v in rows.items()}
    return out

# ---- strong noise world ----
def gen_noise_world(rng, k, rounds=6):
    # like gen_skill_world 'noise' but with exponent k
    nL = nF = 20
    def make_skills(n):
        g = rng.normal(0, 1, n); spec = rng.normal(0, 1, (n, 3))
        skills = 0.75 * g[:, None] + 0.66 * spec
        return skills, skills.mean(axis=1)
    Ls, Lo = make_skills(nL); Fs, Fo = make_skills(nF)
    sev_L = rng.laplace(0, 1.0, nL); sev_F = rng.laplace(0, 1.0, nF)
    pairings = np.array([rng.permutation(nF) for _ in range(rounds)])
    edges = []
    sd_L = 0.5 * np.exp(-k * Lo); sd_F = 0.5 * np.exp(-k * Fo)
    for r in range(rounds):
        for li in range(nL):
            fi = int(pairings[r, li]); chem = rng.normal(0, 0.7)
            lf = 5.5 + 0.8 * Fs[fi] + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, sd_L[li], 3)
            fl = 5.5 + 0.8 * Ls[li] + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, sd_F[fi], 3)
            edges.append(('L', li, 'F', fi, float(np.clip(lf, 0, 10).mean()), np.clip(lf, 0, 10)))
            edges.append(('F', fi, 'L', li, float(np.clip(fl, 0, 10).mean()), np.clip(fl, 0, 10)))
    return dict(Lo=Lo, Fo=Fo, edges=edges, sd_L=sd_L, sd_F=sd_F)

def est_tied_accuracy(M, rater_skill_z):
    # w_i = exp(2*delta*z_i), delta by grid on in-sample weighted SSE
    base = float(np.nanmean(M))
    best = None
    for delta in (-0.4, -0.2, 0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        w = np.exp(2 * delta * rater_skill_z)
        a, s = est_als(M, weights=w)
        resid = M - base - a[None, :] - s[:, None]
        sse = float(np.nansum(w[:, None] * resid ** 2))
        if best is None or sse < best[0]:
            best = (sse, delta, a)
    return best[2], best[1]

def run_noise(R=150, seed=81):
    rng = np.random.default_rng(seed)
    out = {}
    for k in (0.4, 0.8):
        rows = {'additive': [], 'reliability': [], 'prestige_mild': [],
                'tied_accuracy': [], 'oracle': []}
        deltas = []
        for rep in range(R):
            d = gen_noise_world(rng, k)
            ML = arrays_for_role(d['edges'], 'L', 20, 20); MF = arrays_for_role(d['edges'], 'F', 20, 20)
            aL0, _ = est_als(ML); aF0, _ = est_als(MF)
            zL, zF = zscore(aL0), zscore(aF0)
            for M, truth, rz, sd in ((ML, d['Lo'], zF, d['sd_F']),
                                     (MF, d['Fo'], zL, d['sd_L'])):
                # note: raters of ML are followers, their sd is sd_F; raters of MF are leaders, sd_L
                rows['additive'].append(eval_est(truth, est_als(M)[0]))
                from sim import est_als_reliability
                rows['reliability'].append(eval_est(truth, est_als_reliability(M)[0]))
                w_prest = np.clip(1 + 0.5 * rz, 0.5, 2.0)
                rows['prestige_mild'].append(eval_est(truth, est_als(M, weights=w_prest)[0]))
                a_tied, delta = est_tied_accuracy(M, rz)
                rows['tied_accuracy'].append(eval_est(truth, a_tied)); deltas.append(delta)
                w_or = 1.0 / (sd ** 2)
                rows['oracle'].append(eval_est(truth, est_als(M, weights=w_or)[0]))
        out[f'noise_k{k}'] = {n: dict(spearman=float(np.mean([x['spearman'] for x in v])),
                                      top5=float(np.mean([x['top5'] for x in v]))) for n, v in rows.items()}
        out[f'noise_k{k}']['delta_median'] = float(np.median(deltas))
        out[f'noise_k{k}']['delta_mean'] = float(np.mean(deltas))
    return out

if __name__ == '__main__':
    print('=== podium / canonical ===', flush=True)
    p = run_podium()
    print(json.dumps(p, indent=2), flush=True)
    with open('results_audit_podium.json', 'w') as f: json.dump(p, f, indent=2)
    print('=== collusion ===', flush=True)
    c = run_collusion()
    print(json.dumps(c, indent=2), flush=True)
    with open('results_audit_collusion.json', 'w') as f: json.dump(c, f, indent=2)
    print('=== strong noise ===', flush=True)
    n = run_noise()
    print(json.dumps(n, indent=2), flush=True)
    with open('results_audit_noise.json', 'w') as f: json.dump(n, f, indent=2)
