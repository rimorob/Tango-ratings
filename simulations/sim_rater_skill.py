"""
Does rater SKILL belong in the model, beyond rater bias?
User point: skilled dancers notice skill better.
Two distinct mechanisms, tested separately:
 S1 discrimination: gamma_i = 1 + 0.3*skill_i (skilled raters spread scores
    out, unskilled compress toward the mean). gamma tied to skill = 1 param.
 S2 precision: noise SD per rater = 0.5*exp(-0.4*skill_i) (skilled raters
    less noisy). Reliability weights should capture this.
 S3 both.
Note: the 0.4*skill_i LEVEL term in the base sim is already absorbed into
rater bias s_i (constant per rater), so it is not a missing term.
Estimators per role:
 - additive ALS (canonical)
 - ALS + reliability weights (residual-variance weights, from sim.py)
 - free gamma (per-rater slope, lam=5, from sim_interaction)
 - skill-tied gamma: gamma_i = 1 + beta * skill_rater_z, beta chosen by
   grid search on in-sample SSE (1 global param, not 40), skill_rater from
   the opposite role's ALS estimate
 - prestige mild (weight = clip(1+0.5*z_rater, 0.5, 2)), from run_outer
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_als, est_als_reliability, run_outer
from sim_interaction import est_interaction_als
from sim_glinternet import est_given_gamma

def gen_skill_world(rng, rounds=6, mode='discrim'):
    # start from gen_gamma machinery but override gamma / noise per rater
    # gen_gamma returns edges built with its own gamma; rebuild manually here
    # by copying its structure with skill-dependent gamma/noise.
    nL = nF = 20
    def make_skills(n):
        g = rng.normal(0, 1, n)
        spec = rng.normal(0, 1, (n, 3))
        skills = 0.75 * g[:, None] + 0.66 * spec
        return skills, skills.mean(axis=1)
    Ls, Lo = make_skills(nL); Fs, Fo = make_skills(nF)
    sev_L = rng.laplace(0, 1.0, nL); sev_F = rng.laplace(0, 1.0, nF)
    pairings = np.array([rng.permutation(nF) for _ in range(rounds)])
    edges = []
    for r in range(rounds):
        for li in range(nL):
            fi = int(pairings[r, li])
            chem = rng.normal(0, 0.7)
            # leader rates follower: rater skill Lo[li]
            gL = 1 + 0.3 * Lo[li] if mode in ('discrim', 'both') else 1.0
            sdL = 0.5 * np.exp(-0.4 * Lo[li]) if mode in ('noise', 'both') else 0.5
            rating_LF = 5.5 + 0.8 * gL * Fs[fi] + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, sdL, 3)
            gF = 1 + 0.3 * Fo[fi] if mode in ('discrim', 'both') else 1.0
            sdF = 0.5 * np.exp(-0.4 * Fo[fi]) if mode in ('noise', 'both') else 0.5
            rating_FL = 5.5 + 0.8 * gF * Ls[li] + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, sdF, 3)
            edges.append(('L', li, 'F', fi, float(np.clip(rating_LF, 0, 10).mean()), np.clip(rating_LF, 0, 10)))
            edges.append(('F', fi, 'L', li, float(np.clip(rating_FL, 0, 10).mean()), np.clip(rating_FL, 0, 10)))
    return dict(Lo=Lo, Fo=Fo, edges=edges, gam_L=1 + 0.3 * Lo, gam_F=1 + 0.3 * Fo)

def est_skill_tied_gamma(M, rater_skill_z):
    """gamma_i = 1 + beta*z_i, beta by grid on in-sample SSE, then est_given_gamma."""
    base = float(np.nanmean(M))
    best = None
    for beta in (-0.2, 0.0, 0.2, 0.3, 0.4, 0.6, 0.8):
        gamma = np.clip(1 + beta * rater_skill_z, 0.3, 1.8)
        a, s = est_given_gamma(M, gamma)
        resid = M - base - (a[None, :] * gamma[:, None]) - s[:, None]
        sse = float(np.nansum(resid ** 2))
        if best is None or sse < best[0]:
            best = (sse, beta, a, gamma)
    return best[2], best[1], best[3]

def run(R=100, mode='discrim', seed=41):
    rng = np.random.default_rng(seed)
    names = ['additive', 'reliability', 'free_gamma', 'skill_tied_gamma', 'prestige_mild']
    agg = {n: [] for n in names}
    betas = []
    for rep in range(R):
        data = gen_skill_world(rng, mode=mode)
        ML = arrays_for_role(data['edges'], 'L', 20, 20)
        MF = arrays_for_role(data['edges'], 'F', 20, 20)
        # cross-role rater skill z (from opposite ALS)
        aL0, _ = est_als(ML); aF0, _ = est_als(MF)
        from sim import zscore
        zL, zF = zscore(aL0), zscore(aF0)
        # prestige mild via run_outer
        estL_m, estF_m, _ = run_outer(data, mode='mild')
        for M, truth, rz, prestige in ((ML, data['Lo'], zF, estL_m), (MF, data['Fo'], zL, estF_m)):
            agg['additive'].append(eval_est(truth, est_als(M)[0]))
            agg['reliability'].append(eval_est(truth, est_als_reliability(M)[0]))
            agg['free_gamma'].append(eval_est(truth, est_interaction_als(M, lam_g=5)[0]))
            a_tied, beta, _ = est_skill_tied_gamma(M, rz)
            agg['skill_tied_gamma'].append(eval_est(truth, a_tied))
            betas.append(beta)
            agg['prestige_mild'].append(eval_est(truth, prestige))
    out = {n: dict(spearman=float(np.mean([x['spearman'] for x in v])),
                   rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                   top5=float(np.mean([x['top5'] for x in v]))) for n, v in agg.items()}
    out['beta_median'] = float(np.median(betas))
    out['beta_mean'] = float(np.mean(betas))
    return out

if __name__ == '__main__':
    for mode in ('discrim', 'noise', 'both'):
        print(f"\n=== rater skill world: {mode} ===", flush=True)
        s = run(R=100, mode=mode, seed=41)
        print(json.dumps(s, indent=2), flush=True)
        with open(f'results_rater_skill_{mode}.json', 'w') as f:
            json.dump(s, f, indent=2)
