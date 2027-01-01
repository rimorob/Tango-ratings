"""
Competitor-judged J&J simulation.
Ground truth: latent skill per dancer (3 axes, correlated).
Generative rating:
  rating(i->j, axis) = 5.5 + 0.8*skill_j_axis + 0.4*skill_i_overall
                      + chem_ij (shared, symmetric) + severity_i + noise
  chem ~ N(0,0.7), severity ~ Laplace(0,1.0) (SD ~1.41, heavy tails), noise ~ N(0,0.5) per axis.
This gives reciprocal-rating rho ~0.6-0.7 by construction (shared chem
+ each rater's own skill entering both directions).
Pairings: 20 leaders, 20 followers, 6 rounds, random permutation each round, no repeats (approx).
Estimators compared on OVERALL score (mean of 3 axes).
"""
import numpy as np, json
from scipy.stats import spearmanr

rng_global = np.random.default_rng(0)


def partners(rng, rounds, n=20):
    """rounds x n array: partners[r][leader] = follower. Nobody meets twice,
    as in the app (a randomly relabelled Latin square)."""
    lead, follow = rng.permutation(n), rng.permutation(n)
    out = np.zeros((rounds, n), int)
    for r, shift in enumerate(rng.choice(n, rounds, replace=False)):
        out[r, lead] = follow[(np.arange(n) + shift) % n]
    return out

def gen_one(rng, nL=20, nF=20, rounds=6, strategic=False):
    # truth
    def make_skills(n):
        g = rng.normal(0,1,n)
        spec = rng.normal(0,1,(n,3))
        skills = 0.75*g[:,None] + 0.66*spec  # var ~1, axis corr ~0.56
        return skills, skills.mean(axis=1)
    Ls, Lo = make_skills(nL)
    Fs, Fo = make_skills(nF)
    sev_L = rng.laplace(0,1.0,nL); sev_F = rng.laplace(0,1.0,nF)
    # strategic raters: 20% of each role
    strat_L = np.zeros(nL,bool); strat_F = np.zeros(nF,bool)
    if strategic:
        strat_L[rng.choice(nL, size=4, replace=False)] = True
        strat_F[rng.choice(nF, size=4, replace=False)] = True
    # pairings: rounds x nL leader idx -> follower idx
    pairings = partners(rng, rounds, nL)  # rounds x nL
    # ratings: list of (rater_role, rater_idx, target_role, target_idx, rating_overall, rating_axes)
    edges = []  # dicts as tuples
    for r in range(rounds):
        for li in range(nL):
            fi = int(pairings[r,li])
            chem = rng.normal(0,0.7)
            # leader rates follower
            noise = rng.normal(0,0.5,3)
            rating_LF = 5.5 + 0.8*Fs[fi] + 0.4*Lo[li] + chem + sev_L[li] + noise
            # follower rates leader
            noise2 = rng.normal(0,0.5,3)
            rating_FL = 5.5 + 0.8*Ls[li] + 0.4*Fo[fi] + chem + sev_F[fi] + noise2
            if strategic and strat_L[li] and Fo[fi] > 0.8:
                rating_LF = rating_LF - 2.0
            if strategic and strat_F[fi] and Lo[li] > 0.8:
                rating_FL = rating_FL - 2.0
            rating_LF = np.clip(rating_LF, 1, 10)
            rating_FL = np.clip(rating_FL, 1, 10)
            edges.append(('L',li,'F',fi, rating_LF.mean(), rating_LF))
            edges.append(('F',fi,'L',li, rating_FL.mean(), rating_FL))
    return dict(Ls=Ls, Lo=Lo, Fs=Fs, Fo=Fo, sev_L=sev_L, sev_F=sev_F,
                pairings=pairings, edges=edges, strat_L=strat_L, strat_F=strat_F)

def arrays_for_role(edges, target_role, n_target, n_rater):
    # ratings matrix rater x target, nan if no edge; overall rating
    total = np.zeros((n_rater, n_target)); count = np.zeros((n_rater, n_target))
    for (rr, ri, tr, ti, overall, axes) in edges:
        if tr == target_role:
            total[ri, ti] += overall; count[ri, ti] += 1
    # several songs with one partner make one cell: their mean, as in the app
    return np.where(count > 0, total / np.maximum(count, 1), np.nan)

def zscore(x):
    x = np.asarray(x, float)
    return (x - x.mean()) / (x.std() + 1e-9)

def spear(a,b):
    return spearmanr(a,b).correlation

def topk_overlap(truth, est, k=5):
    t = set(np.argsort(-truth)[:k]); e = set(np.argsort(-est)[:k])
    return len(t & e)

def eval_est(truth, est):
    return dict(spearman=float(spear(truth, est)),
                rmse_z=float(np.sqrt(np.mean((zscore(truth)-zscore(est))**2))),
                top5=int(topk_overlap(truth, est, 5)),
                top8=int(topk_overlap(truth, est, 8)))

def est_naive(M):
    return np.nanmean(M, axis=0)

def est_median(M):
    return np.nanmedian(M, axis=0)

def est_rater_centered(M):
    grand = np.nanmean(M)
    rmean = np.nanmean(M, axis=1, keepdims=True)
    Mc = M - (rmean - grand)
    return np.nanmean(Mc, axis=0)

def est_rater_z(M):
    rmean = np.nanmean(M, axis=1, keepdims=True)
    rsd = np.nanstd(M, axis=1, keepdims=True)
    rsd = np.where(rsd < 0.2, 0.2, rsd)
    Mz = (M - rmean) / rsd
    return np.nanmean(Mz, axis=0)

def est_iter_skill_weighted(M, mode='mild', iters=30):
    """User proposal: weight votes by rater's current estimated skill, iterate.
    Mild: w = clip(1+0.5*z_rater, 0.5, 2). Aggressive: w = exp(z_rater) clip 0.2-5.
    No severity correction, no damping on skill except standardisation each iter."""
    est = est_rater_centered(M)
    est_z = zscore(est)
    # rater skill is the *other* role's estimate; here within this call we only
    # have one role's targets, so rater skill must be passed in real system from
    # the opposite-role estimate. In simulation we approximate rater skill by
    # the rater's own target-estimate from the opposite matrix -- handled by caller
    # via rater_skill_z argument? For standalone, use est of raters as if same pool
    # (this already flatters the method). We implement the cross-role version in run_one.
    return est

def est_iter_skill_weighted_cross(M, rater_skill_z, mode='mild', iters=30, damp=1.0):
    # rater_skill_z: z-scored skill of each rater (from opposite role)
    w = np.ones(M.shape[0])
    est = est_rater_centered(M)
    hist_change = []
    for it in range(iters):
        if mode == 'mild':
            w = np.clip(1 + 0.5*rater_skill_z, 0.5, 2.0)
        elif mode == 'aggressive':
            w = np.clip(np.exp(rater_skill_z), 0.2, 5.0)
        elif mode == 'mild_damped':
            w = np.clip(1 + 0.5*rater_skill_z, 0.5, 2.0)
        # weighted mean per target
        num = np.nansum(M * w[:,None], axis=0)
        den = np.nansum(np.where(np.isnan(M), 0, 1) * w[:,None], axis=0)
        new_est = num / np.maximum(den, 1e-9)
        new_z = zscore(new_est)
        # update rater skill? In user's proposal rater skill IS this same estimate
        # for the opposite role, so in full system the two roles update each other.
        # Here rater_skill_z is fixed per call (one pass of the outer loop).
        # Convergence within this call is trivial (w fixed) -- the interesting
        # convergence is the outer cross-role loop, simulated in run_outer().
        change = np.max(np.abs(new_z - zscore(est)))
        hist_change.append(float(change))
        if damp < 1.0:
            est = damp*new_est + (1-damp)*est
        else:
            est = new_est
        if change < 1e-6:
            break
    return est, w, hist_change

def est_als(M, lam=2.0, iters=50, damp=0.5, weights=None):
    """Joint target + rater-severity, shrinkage, damped ALS. Rating = base + target + severity."""
    base = float(np.nanmean(M))
    n_r, n_t = M.shape
    target = np.zeros(n_t); sev = np.zeros(n_r)
    if weights is None:
        W = np.ones_like(M)
    else:
        W = np.tile(np.asarray(weights)[:,None], (1, n_t))
    W = np.where(np.isnan(M), 0, W)
    Mc = M - base
    for it in range(iters):
        # target update
        resid = Mc - sev[:,None]
        num = np.nansum(W * np.where(np.isnan(M), 0, resid), axis=0)
        den = np.nansum(W, axis=0) + lam
        new_t = num / den
        # severity update
        resid2 = Mc - new_t[None,:]
        num2 = np.nansum(W * np.where(np.isnan(M), 0, resid2), axis=1)
        den2 = np.nansum(W, axis=1) + lam
        new_s = num2 / den2
        # centre severity to 0 mean for identifiability
        new_s = new_s - new_s.mean()
        target = damp*new_t + (1-damp)*target
        sev = damp*new_s + (1-damp)*sev
    return target, sev

def est_als_reliability(M):
    target, sev = est_als(M)
    base = float(np.nanmean(M))
    resid = M - base - target[None,:] - sev[:,None]
    # per-rater residual variance
    var = np.nanmean(resid**2, axis=1)
    w = 1.0/(var + 0.5)
    w = np.clip(w / np.median(w), 0.5, 2.0)
    target2, sev2 = est_als(M, weights=w)
    return target2, w

def est_elo(edges, target_role, n_target, n_rater, K=32):
    # Pool both roles in one Elo table (as a forced implementation would).
    # Elo dict keyed ('L',i)/('F',i)
    elo = {}
    for role, n in (('L',20),('F',20)):
        for i in range(n):
            elo[(role,i)] = 1500.0
    # need per-dance pair: group edges by dance (round, leader, follower)
    # edges are in order: LF then FL per dance, so pair consecutive
    for k in range(0, len(edges), 2):
        e1 = edges[k]; e2 = edges[k+1]
        # e1: L->F rating of F ; e2: F->L rating of L
        # winner = the dancer rated higher
        if e1[4] > e2[4]:
            winner = ('F', e1[3]); loser = ('L', e1[1])
        elif e2[4] > e1[4]:
            winner = ('L', e2[3]); loser = ('F', e2[1])
        else:
            continue
        Ew = 1/(1+10**((elo[loser]-elo[winner])/400))
        El = 1/(1+10**((elo[winner]-elo[loser])/400))
        elo[winner] += K*(1-Ew)
        elo[loser] += K*(0-El)
    out = np.array([elo[(target_role,i)] for i in range(n_target)])
    return out

def run_outer(data, mode='mild'):
    """Full cross-role iteration for the user's proposal:
    leaders' scores weight followers' votes and vice versa, iterate outer loop."""
    ML = arrays_for_role(data['edges'],'L',20,20)  # raters=F, targets=L
    MF = arrays_for_role(data['edges'],'F',20,20)  # raters=L, targets=F
    estL = est_rater_centered(ML); estF = est_rater_centered(MF)
    changes = []
    wL_hist=[]; wF_hist=[]
    for it in range(30):
        zL = zscore(estL); zF = zscore(estF)
        newL, wF, _ = est_iter_skill_weighted_cross(ML, zF, mode=mode)
        newF, wL, _ = est_iter_skill_weighted_cross(MF, zL, mode=mode)
        ch = max(np.max(np.abs(zscore(newL)-zL)), np.max(np.abs(zscore(newF)-zF)))
        changes.append(float(ch))
        estL, estF = newL, newF
        wL_hist.append(wL); wF_hist.append(wF)
        if ch < 1e-4:
            break
    # weight concentration: share of top 4 raters (20%)
    def top_share(w):
        s = np.sort(w)[::-1]; return float(s[:4].sum()/s.sum())
    return estL, estF, dict(iters=len(changes), final_change=changes[-1],
                            max_change=max(changes), top_share_L=top_share(wL_hist[-1]),
                            top_share_F=top_share(wF_hist[-1]), changes=changes)

def run_replicates(R=200, rounds=6, strategic=False, seed=1):
    rng = np.random.default_rng(seed)
    agg = {}
    rho_list=[]
    outer_mild=[]; outer_agg=[]
    for rep in range(R):
        data = gen_one(rng, rounds=rounds, strategic=strategic)
        # rho between reciprocal overall ratings
        # rebuild pairs
        pairs=[]
        for k in range(0,len(data['edges']),2):
            pairs.append((data['edges'][k][4], data['edges'][k+1][4]))
        pairs=np.array(pairs)
        rho_list.append(float(np.corrcoef(pairs[:,0], pairs[:,1])[0,1]))
        ML = arrays_for_role(data['edges'],'L',20,20)
        MF = arrays_for_role(data['edges'],'F',20,20)
        estimators = {}
        for role, M, truth in (('L',ML,data['Lo']),('F',MF,data['Fo'])):
            estimators[role] = {
                'naive': est_naive(M),
                'median': est_median(M),
                'rater_centered': est_rater_centered(M),
                'rater_z': est_rater_z(M),
                'als': est_als(M)[0],
                'als_reliab': est_als_reliability(M)[0],
                'elo': est_elo(data['edges'], role, 20, 20),
            }
        # outer iterative skill-weighted
        estL_m, estF_m, info_m = run_outer(data, mode='mild')
        estL_a, estF_a, info_a = run_outer(data, mode='aggressive')
        estimators['L']['iter_mild'] = estL_m; estimators['F']['iter_mild'] = estF_m
        estimators['L']['iter_agg'] = estL_a; estimators['F']['iter_agg'] = estF_a
        outer_mild.append(info_m); outer_agg.append(info_a)
        for role, truth in (('L',data['Lo']),('F',data['Fo'])):
            for name, est in estimators[role].items():
                key = name
                agg.setdefault(key, []).append(eval_est(truth, est))
    # summarise
    summary={}
    for k,v in agg.items():
        summary[k]=dict(
            spearman=float(np.mean([x['spearman'] for x in v])),
            spearman_sd=float(np.std([x['spearman'] for x in v])),
            rmse_z=float(np.mean([x['rmse_z'] for x in v])),
            top5=float(np.mean([x['top5'] for x in v])),
            top8=float(np.mean([x['top8'] for x in v])),
        )
    summary['_rho']=dict(mean=float(np.mean(rho_list)), sd=float(np.std(rho_list)))
    summary['_outer_mild']=dict(iters=float(np.mean([x['iters'] for x in outer_mild])),
        final_change=float(np.mean([x['final_change'] for x in outer_mild])),
        top_share=float(np.mean([(x['top_share_L']+x['top_share_F'])/2 for x in outer_mild])))
    summary['_outer_agg']=dict(iters=float(np.mean([x['iters'] for x in outer_agg])),
        final_change=float(np.mean([x['final_change'] for x in outer_agg])),
        top_share=float(np.mean([(x['top_share_L']+x['top_share_F'])/2 for x in outer_agg])))
    return summary

if __name__ == '__main__':
    import sys
    print("=== BASE: 20+20 dancers, 6 dances each, 200 reps ===")
    s = run_replicates(R=200, rounds=6, strategic=False, seed=1)
    print(json.dumps(s, indent=2))
    print("\n=== STRATEGIC: 20% raters downvote true top rivals by -2, 100 reps ===")
    s2 = run_replicates(R=100, rounds=6, strategic=True, seed=7)
    print(json.dumps(s2, indent=2))
    print("\n=== POWER: 3 dances, 100 reps ===")
    s3 = run_replicates(R=100, rounds=3, strategic=False, seed=3)
    print(json.dumps({k:v for k,v in s3.items() if k in ('naive','rater_centered','als','als_reliab','iter_mild')}, indent=2))
    print("\n=== POWER: 10 dances, 100 reps ===")
    s4 = run_replicates(R=100, rounds=10, strategic=False, seed=4)
    print(json.dumps({k:v for k,v in s4.items() if k in ('naive','rater_centered','als','als_reliab','iter_mild')}, indent=2))
    with open('results.json','w') as f:
        json.dump({'base':s,'strategic':s2,'power3':s3,'power10':s4}, f, indent=2)
