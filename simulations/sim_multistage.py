"""
Two-stage / multi-round design: better dancers get more dances.
Stage 1: everyone dances 6 rounds (canonical).
Stage 2: top K leaders and top K followers (by stage-1 ALS estimate)
dance E extra rounds among themselves. Re-estimate on ALL ratings.
Compare, 100 reps:
 - 6 dances for all (canonical)
 - 9 dances for all (upper bound, everyone dances more)
 - two-stage K=10, E=3 (top dancers 9 dances, others 6)
 - two-stage K=8, E=3
Also report: how often the true top 5 are in the stage-1 top K (selection risk).
Generative model is sim.py gen_one, extended here to allow extra rounds
restricted to a subset of dancers.
"""
import numpy as np, json
from sim import gen_one, arrays_for_role, eval_est, est_als, zscore

def extra_edges(rng, data, top_L, top_F, extra_rounds=3):
    # top_L/top_F are index arrays (leader idx, follower idx) in the top pool.
    # Random pairings within the pool each extra round.
    Ls, Fs = data['Ls'], data['Fs']
    Lo, Fo = data['Lo'], data['Fo']
    sev_L, sev_F = data['sev_L'], data['sev_F']
    edges = []
    K = len(top_L)
    for r in range(extra_rounds):
        perm = rng.permutation(K)
        for k in range(K):
            li = int(top_L[k]); fi = int(top_F[perm[k]])
            chem = rng.normal(0, 0.7)
            rating_LF = 5.5 + 0.8 * Fs[fi] + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3)
            rating_FL = 5.5 + 0.8 * Ls[li] + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3)
            edges.append(('L', li, 'F', fi, float(np.clip(rating_LF, 0, 10).mean()), np.clip(rating_LF, 0, 10)))
            edges.append(('F', fi, 'L', li, float(np.clip(rating_FL, 0, 10).mean()), np.clip(rating_FL, 0, 10)))
    return edges

def run(R=100, seed=51):
    rng = np.random.default_rng(seed)
    names = ['6_all', '9_all', 'two_stage_K10_E3', 'two_stage_K8_E3']
    agg = {n: [] for n in names}
    sel_top5_in_K10 = []; sel_top5_in_K8 = []
    for rep in range(R):
        data6 = gen_one(rng, rounds=6)
        data9 = gen_one(rng, rounds=9)  # NOTE: different random draw; used only as a rough upper bound, not paired
        # stage 1 estimates from 6 dances
        ML6 = arrays_for_role(data6['edges'], 'L', 20, 20)
        MF6 = arrays_for_role(data6['edges'], 'F', 20, 20)
        estL6 = est_als(ML6)[0]; estF6 = est_als(MF6)[0]
        topL10 = np.argsort(-estL6)[:10]; topF10 = np.argsort(-estF6)[:10]
        topL8 = np.argsort(-estL6)[:8]; topF8 = np.argsort(-estF6)[:8]
        for truth, est in ((data6['Lo'], estL6), (data6['Fo'], estF6)):
            t5 = set(np.argsort(-truth)[:5])
            sel_top5_in_K10.append(len(t5 & set(np.argsort(-est)[:10])) / 5)
            sel_top5_in_K8.append(len(t5 & set(np.argsort(-est)[:8])) / 5)
        # two-stage estimates
        for K, topL, topF, key in ((10, topL10, topF10, 'two_stage_K10_E3'),
                                   (8, topL8, topF8, 'two_stage_K8_E3')):
            edges2 = list(data6['edges']) + extra_edges(rng, data6, topL, topF, extra_rounds=3)
            for M, truth in ((arrays_for_role(edges2, 'L', 20, 20), data6['Lo']),
                             (arrays_for_role(edges2, 'F', 20, 20), data6['Fo'])):
                agg[key].append(eval_est(truth, est_als(M)[0]))
        # baselines
        for M, truth in ((ML6, data6['Lo']), (MF6, data6['Fo'])):
            agg['6_all'].append(eval_est(truth, est_als(M)[0]))
        ML9 = arrays_for_role(data9['edges'], 'L', 20, 20)
        MF9 = arrays_for_role(data9['edges'], 'F', 20, 20)
        for M, truth in ((ML9, data9['Lo']), (MF9, data9['Fo'])):
            agg['9_all'].append(eval_est(truth, est_als(M)[0]))
    out = {n: dict(spearman=float(np.mean([x['spearman'] for x in v])),
                   rmse_z=float(np.mean([x['rmse_z'] for x in v])),
                   top5=float(np.mean([x['top5'] for x in v]))) for n, v in agg.items()}
    out['true_top5_in_stage1_top10'] = float(np.mean(sel_top5_in_K10))
    out['true_top5_in_stage1_top8'] = float(np.mean(sel_top5_in_K8))
    out['extra_dances_per_top_dancer'] = 3
    out['total_dances_top'] = 9
    out['total_dances_others'] = 6
    return out

if __name__ == '__main__':
    print(json.dumps(run(R=100, seed=51), indent=2), flush=True)
