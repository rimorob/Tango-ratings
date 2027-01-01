"""9 dances: 9 different songs vs 3 same-orchestra tandas.

Question: for the 9-dance scenario, should the extra dances be 9 different
songs (9 partners, 1 song each, orchestras cycled) or 3 tandas (3 partners,
3 songs each, one tanda per orchestra: Pugliese / D'Arienzo / Calo)?

Each dancer has an orchestra affinity u_j,o ~ N(0, 0.4): how much better or
worse they dance to that orchestra than their general skill. Scores within
a tanda share the partner, the chemistry, the rater's bias and the
orchestra, so they are not independent measurements -- treating them as
9 independent scores is pseudoreplication. The fix is to collapse each
tanda to its mean first (3 independent scores).

Designs (all 9 scores per dancer, ALS ridge, Laplace(0,1) rater bias):
  A  9 songs:   9 partners, 1 song each, orchestras cycled 0,1,2
  B  3 tandas:  3 partners, 3 songs each, one orchestra per tanda
  Bc 3 tandas collapsed to 3 tanda means, then ALS
Reference: 6 dances, 6 partners, 1 song each.
Target: general skill (mean across axes), Spearman + top-5.
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_als


def make_skills(rng, n):
    g = rng.normal(0, 1, n)
    spec = rng.normal(0, 1, (n, 3))
    skills = 0.75 * g[:, None] + 0.66 * spec
    return skills, skills.mean(axis=1)


def run_design(rng, design, sig_u=0.4, reps=200):
    rows = []
    for _ in range(reps):
        Ls, Lo = make_skills(rng, 20)
        Fs, Fo = make_skills(rng, 20)
        # orchestra affinities: per dancer, per orchestra (0=Pugliese, 1=D'Arienzo, 2=Calo)
        uL = rng.normal(0, sig_u, (20, 3))
        uF = rng.normal(0, sig_u, (20, 3))
        sev_L = rng.laplace(0, 1.0, 20)
        sev_F = rng.laplace(0, 1.0, 20)
        edges = []  # (rater_role, rater_idx, target_role, target_idx, overall, axes, tanda_id)
        if design in ('A', 'six'):
            nrounds = 9 if design == 'A' else 6
            for r in range(nrounds):
                perm = rng.permutation(20)
                o = r % 3
                for li in range(20):
                    fi = int(perm[li])
                    chem = rng.normal(0, 0.7)
                    rLF = np.clip(5.5 + 0.8 * (Fs[fi] + uF[fi, o]) + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3), 0, 10)
                    rFL = np.clip(5.5 + 0.8 * (Ls[li] + uL[li, o]) + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3), 0, 10)
                    edges.append(('L', li, 'F', fi, float(rLF.mean()), rLF, (r, li)))
                    edges.append(('F', fi, 'L', li, float(rFL.mean()), rFL, (r, li)))
        elif design == 'B2':
            # CORRECTED tanda design: tandas kept structurally (orchestra
            # blocked in groups of 3 songs), but partners ROTATE every song.
            # 9 partners, 1 song each, rounds 0-2 Pugliese, 3-5 D'Arienzo,
            # 6-8 Calo. Same (partner, orchestra) balance as design A; only
            # the order of orchestras differs, so it should match A.
            for r in range(9):
                perm = rng.permutation(20)
                o = r // 3
                for li in range(20):
                    fi = int(perm[li])
                    chem = rng.normal(0, 0.7)
                    rLF = np.clip(5.5 + 0.8 * (Fs[fi] + uF[fi, o]) + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3), 0, 10)
                    rFL = np.clip(5.5 + 0.8 * (Ls[li] + uL[li, o]) + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3), 0, 10)
                    edges.append(('L', li, 'F', fi, float(rLF.mean()), rLF, (r, li)))
                    edges.append(('F', fi, 'L', li, float(rFL.mean()), rFL, (r, li)))
        elif design in ('B', 'Bc'):
            for t in range(3):
                perm = rng.permutation(20)
                o = t
                for li in range(20):
                    fi = int(perm[li])
                    chem = rng.normal(0, 0.7)  # one chemistry per partner (tanda)
                    for s in range(3):
                        rLF = np.clip(5.5 + 0.8 * (Fs[fi] + uF[fi, o]) + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3), 0, 10)
                        rFL = np.clip(5.5 + 0.8 * (Ls[li] + uL[li, o]) + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3), 0, 10)
                        edges.append(('L', li, 'F', fi, float(rLF.mean()), rLF, (t, li)))
                        edges.append(('F', fi, 'L', li, float(rFL.mean()), rFL, (t, li)))
        if design == 'Bc':
            # collapse each tanda (3 songs, same partner) to its mean score
            from collections import defaultdict
            agg = defaultdict(list)
            for e in edges:
                agg[(e[0], e[1], e[2], e[3], e[6])].append(e[4])
            edges = [(rr, ri, tr, ti, float(np.mean(v)), None, tid)
                     for (rr, ri, tr, ti, tid), v in agg.items()]
        for M, truth in ((arrays_for_role([(e[0], e[1], e[2], e[3], e[4], e[5]) for e in edges], 'L', 20, 20), Lo),
                         (arrays_for_role([(e[0], e[1], e[2], e[3], e[4], e[5]) for e in edges], 'F', 20, 20), Fo)):
            rows.append(eval_est(truth, est_als(M)[0]))
    return dict(spearman=round(float(np.mean([x['spearman'] for x in rows])), 3),
                top5=round(float(np.mean([x['top5'] for x in rows])), 2),
                n=len(rows))


if __name__ == '__main__':
    out = {}
    for sig_u in (0.4, 0.25):
        out[f'sig_u={sig_u}'] = {}
        for design in ('six', 'A', 'B', 'Bc', 'B2'):
            rng = np.random.default_rng(11)
            out[f'sig_u={sig_u}'][design] = run_design(rng, design, sig_u=sig_u)
            print(f'sig_u={sig_u} design={design}', out[f'sig_u={sig_u}'][design])
    with open('results_tanda.json', 'w') as f:
        json.dump(out, f, indent=2)
