"""
Interaction re-run.
Truth now: rating(i->j) = 5.5 + gamma_i * skill_j + 0.4*skill_i
                         + chem_ij + severity_i + noise
gamma_i ~ N(1, gamma_sd), clipped [0.3, 1.8].  gamma_sd=0 is additive truth.
severity_i ~ Laplace(0,1.0) (SD ~1.41, heavy tails).
Estimators (per role, on overall rating):
 A additive ALS (misspecified when gamma_sd>0)
 B interaction ALS: y = s_i + g_i * a_j, g_i shrunk to 1, s_i/a_j shrunk to 0
 C rater-z (centre+scale per rater)
Also: direct ridge (analytical steady state) for A, and iteration curves.
"""
import numpy as np, json
from scipy.stats import spearmanr
import sys
sys.path.insert(0, '.')
from sim import gen_one, arrays_for_role, zscore, eval_est, est_als, est_rater_z

def gen_gamma(rng, nL=20, nF=20, rounds=6, gamma_sd=0.35):
    # reuse gen_one structure but with gamma: easiest is to regenerate here
    # copying gen_one with gamma term
    def make_skills(n):
        g = rng.normal(0,1,n); spec = rng.normal(0,1,(n,3))
        skills = 0.75*g[:,None] + 0.66*spec
        return skills, skills.mean(axis=1)
    Ls, Lo = make_skills(nL); Fs, Fo = make_skills(nF)
    sev_L = rng.laplace(0,1.0,nL); sev_F = rng.laplace(0,1.0,nF)
    gam_L = np.clip(rng.normal(1,gamma_sd,nL), 0.3, 1.8) if gamma_sd>0 else np.ones(nL)
    gam_F = np.clip(rng.normal(1,gamma_sd,nF), 0.3, 1.8) if gamma_sd>0 else np.ones(nF)
    pairings = np.array([rng.permutation(nF) for _ in range(rounds)])
    edges=[]
    for r in range(rounds):
        for li in range(nL):
            fi=int(pairings[r,li]); chem=rng.normal(0,0.7)
            rating_LF = 5.5 + 0.8*gam_L[li]*Fs[fi] + 0.4*Lo[li] + chem + sev_L[li] + rng.normal(0,0.5,3)
            rating_FL = 5.5 + 0.8*gam_F[fi]*Ls[li] + 0.4*Fo[fi] + chem + sev_F[fi] + rng.normal(0,0.5,3)
            edges.append(('L',li,'F',fi, np.clip(rating_LF,0,10).mean(), np.clip(rating_LF,0,10)))
            edges.append(('F',fi,'L',li, np.clip(rating_FL,0,10).mean(), np.clip(rating_FL,0,10)))
    return dict(Ls=Ls, Lo=Lo, Fs=Fs, Fo=Fo, sev_L=sev_L, sev_F=sev_F,
                gam_L=gam_L, gam_F=gam_F, pairings=pairings, edges=edges)

def est_interaction_als(M, lam_a=2.0, lam_s=2.0, lam_g=10.0, iters=80, damp=0.5):
    """y-base = s_i + g_i*a_j. Init a=additive ALS, s=0, g=1. Damped ALS."""
    base=float(np.nanmean(M))
    Mc = M-base
    a, s = est_als(M)  # warm start
    g = np.ones(M.shape[0])
    mask = ~np.isnan(M)
    Mc0 = np.where(mask, Mc, 0)
    for it in range(iters):
        # a_j update: sum_i g_i*(y - s_i) / (sum_i g_i^2 + lam_a)
        resid = Mc0 - s[:,None]
        num = np.nansum(np.where(mask, g[:,None]*resid, 0), axis=0)
        den = np.nansum(np.where(mask, g[:,None]**2, 0), axis=0) + lam_a
        new_a = num/den
        # s_i update: sum_j (y - g_i*a_j) / (n_i + lam_s)
        resid2 = Mc0 - g[:,None]*new_a[None,:]
        num2 = np.nansum(np.where(mask, resid2, 0), axis=1)
        den2 = mask.sum(axis=1) + lam_s
        new_s = num2/den2; new_s = new_s - new_s.mean()
        # g_i update: sum_j a_j*(y - s_i) / (sum_j a_j^2 + lam_g), shrunk to 1
        # penalised: minimise sum (y-s-g*a)^2 + lam_g*(g-1)^2
        resid3 = Mc0 - new_s[:,None]
        num3 = np.nansum(np.where(mask, new_a[None,:]*resid3, 0), axis=1) + lam_g*1.0
        den3 = np.nansum(np.where(mask, new_a[None,:]**2, 0), axis=1) + lam_g
        new_g = num3/den3
        new_g = np.clip(new_g, 0.3, 1.8)
        a = damp*new_a + (1-damp)*a
        s = damp*new_s + (1-damp)*s
        g = damp*new_g + (1-damp)*g
    return a, s, g

def direct_ridge(M, lam_a=2.0, lam_s=2.0):
    """Analytical steady state for additive model: penalised LS, solved directly.
    Unknowns x=[a_20, s_20], y-base = a_j + s_i. Constraint mean(s)=0 handled
    by penalty + centring after solve (penalty already breaks the shift invariance
    except for the lam terms; we centre s and adjust base-equivalent)."""
    base=float(np.nanmean(M))
    obs_r, obs_c = np.where(~np.isnan(M))
    y = M[obs_r, obs_c]-base
    n_r, n_t = M.shape
    A = np.zeros((len(y), n_r+n_t))
    for k,(i,j) in enumerate(zip(obs_r, obs_c)):
        A[k, j]=1.0; A[k, n_t+i]=1.0
    # penalty rows
    P = np.zeros((n_r+n_t, n_r+n_t))
    np.fill_diagonal(P, np.sqrt([lam_a]*n_t + [lam_s]*n_r))
    A_aug = np.vstack([A, P]); y_aug = np.concatenate([y, np.zeros(n_r+n_t)])
    x, *_ = np.linalg.lstsq(A_aug, y_aug, rcond=None)
    a = x[:n_t]; s = x[n_t:]
    # centre s (shift into a? a is what we score, so keep a as-is after centring s
    # by moving mean(s) into the intercept, which does not change a)
    s = s - s.mean()
    return a, s

def als_iter_curve(M, truth, iters_list=(1,2,3,5,10,20,50)):
    """Run additive ALS, snapshot Spearman/RMSE at given iteration counts."""
    # replicate est_als with snapshots by calling it repeatedly with iters=k
    out={}
    for k in iters_list:
        a,_ = est_als(M, iters=k, damp=0.5)
        out[k]=eval_est(truth, a)
    return out

def run(R=150, rounds=6, gamma_sd=0.35, seed=11):
    rng=np.random.default_rng(seed)
    agg={'additive':[], 'inter_lam5':[], 'inter_lam10':[], 'inter_lam20':[], 'rater_z':[]}
    gamma_err=[]; direct_diff=[]
    curves={}  # iter -> list of evals (additive, leaders+followers pooled)
    for rep in range(R):
        data=gen_gamma(rng, rounds=rounds, gamma_sd=gamma_sd)
        for role, M, truth, gam_true in (('L', arrays_for_role(data['edges'],'L',20,20), data['Lo'], data['gam_F']),
                                          ('F', arrays_for_role(data['edges'],'F',20,20), data['Fo'], data['gam_L'])):
            a_add,_ = est_als(M)
            agg['additive'].append(eval_est(truth, a_add))
            for lam, key in ((5,'inter_lam5'),(10,'inter_lam10'),(20,'inter_lam20')):
                a_int, s_int, g_int = est_interaction_als(M, lam_g=lam)
                agg[key].append(eval_est(truth, a_int))
                if lam==10:
                    gamma_err.append(float(np.sqrt(np.mean((g_int-gam_true)**2))))
            agg['rater_z'].append(eval_est(truth, est_rater_z(M)))
            # direct vs ALS steady state
            a_dir,_ = direct_ridge(M)
            direct_diff.append(float(np.sqrt(np.mean((zscore(a_dir)-zscore(a_add))**2))))
            # iteration curve (only first 20 reps to save time, additive)
            if rep < 30:
                for k, ev in als_iter_curve(M, truth).items():
                    curves.setdefault(k, []).append(ev)
    summary={}
    for k,v in agg.items():
        summary[k]=dict(spearman=float(np.mean([x['spearman'] for x in v])),
                        rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                        top5=float(np.mean([x['top5'] for x in v])),
                        top8=float(np.mean([x['top8'] for x in v])))
    summary['_gamma_rmse_lam10']=float(np.mean(gamma_err))
    summary['_direct_vs_als_rmse_z']=float(np.mean(direct_diff))
    summary['_curve']={str(k): dict(spearman=float(np.mean([x['spearman'] for x in v])),
                                     rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                                     top5=float(np.mean([x['top5'] for x in v])))
                        for k,v in sorted(curves.items())}
    # rho check
    return summary

if __name__=='__main__':
    for gamma_sd, rounds, R, seed in [(0.0,6,150,11),(0.35,6,150,11),(0.35,10,100,12),(0.6,6,100,13)]:
        print(f"\n=== gamma_sd={gamma_sd}, rounds={rounds}, R={R} ===")
        s=run(R=R, rounds=rounds, gamma_sd=gamma_sd, seed=seed)
        print(json.dumps(s, indent=2))
        with open(f'results_interaction_g{gamma_sd}_r{rounds}.json','w') as f:
            json.dump(s,f,indent=2)
