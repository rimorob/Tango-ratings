"""Every simulated figure in the deck, from the estimator the app ships.

    python3 deck_numbers.py [festivals]     (default 1000; writes deck_numbers.json)

Common to all runs: 20 leaders + 20 followers, nobody meets the same partner
twice, scores on the 1-10 line (see sim.py). Rankings are fitted on the mean
of the three axes, exactly as estimator.js does it.
"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor, as_completed

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')   # one core per job is fastest
os.environ.setdefault('VECLIB_MAXIMUM_THREADS', '1')
import numpy as np
from scipy.stats import spearmanr

from sim import arrays_for_role, est_naive, est_rater_centered, partners
from sim_boyfriend import gen, est_trimmed
from sim_boyfriend2 import ranks_desc
from sim_estimator import est_median_polish
from sim_tanda import make_skills
from adopted import adopted

N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
WORLD = {'harsh': 'laplace', 'fair': 'normal'}
METHODS = {'adopted': adopted, 'plain': est_naive, 'trimmed': est_trimmed,
           'bias_only': est_rater_centered, 'polish': lambda M: est_median_polish(M)[0]}


def pools(edges, Lo, Fo):
    for role, truth in (('L', Lo), ('F', Fo)):
        yield role, arrays_for_role([(*e[:5], None) for e in edges], role, 20, 20), truth


def rho(truth, est):
    return float(spearmanr(truth, est).correlation)


def scored(truth, est):
    order = np.argsort(-est)[:3]
    places = [int(ranks_desc(truth)[i]) for i in order]
    return dict(agreement=rho(truth, est), winner=places[0] == 1, exact=places == [1, 2, 3],
                on_podium=1 in places), places


def mean(rows):
    return {k: round(float(np.mean([r[k] for r in rows])), 3) for k in rows[0]}


def basic(world, dances, methods=tuple(METHODS), seed=1):
    rng = np.random.default_rng(seed)
    rows = {m: [] for m in methods}
    podiums, reciprocal, worst_rater = [], [], []
    for _ in range(N):
        edges, Lo, Fo = gen(rng, dances, WORLD[world])
        v = np.array([e[4] for e in edges])
        reciprocal.append(np.corrcoef(v[0::2], v[1::2])[0, 1])
        for role, M, truth in pools(edges, Lo, Fo):
            for m in methods:
                row, places = scored(truth, METHODS[m](M))
                rows[m].append(row)
                if m == 'adopted':
                    podiums.append(places)
    out = {m: mean(r) for m, r in rows.items()}
    if 'adopted' in rows:
        a = [r['agreement'] for r in rows['adopted']]
        out['festival_sd'] = round(float(np.std(a)), 3)
        out['first_ten_podiums'] = podiums[:10]
        hits = np.bincount([sum(p <= 3 for p in x) for x in podiums], minlength=4)
        out['true_top3_on_podium_share'] = [round(float(h / hits.sum()), 3) for h in hits]
    out['reciprocal_correlation'] = round(float(np.mean(reciprocal)), 3)
    return out


def boyfriend(world, dances, delta, who='tenth', seed=2):
    """who='tenth': 2 followers have a leader, and 2 leaders a follower, who
    scores them delta points off when the draw pairs them. 'everyone': all do."""
    rng = np.random.default_rng(seed)
    methods = ('adopted', 'plain', 'trimmed', 'polish')
    moved = {m: [] for m in methods + ('oracle',)}
    stolen = {m: [] for m in methods + ('oracle',)}
    agree = {m: [] for m in methods}
    for _ in range(N):
        edges, Lo, Fo = gen(rng, dances, WORLD[world])
        couples = set()
        for rated in ('F', 'L'):
            k = 20 if who == 'everyone' else 2
            targets = rng.choice(20, k, replace=False)
            fans = rng.choice(20, k, replace=False)
            couples |= {(rated, int(f), int(t)) for f, t in zip(fans, targets)}
        hit = [(e[2], e[1], e[3]) in couples for e in edges]
        boosted = [(e[0], e[1], e[2], e[3], float(np.clip(e[4] + delta, 1, 10)) if h else e[4], None)
                   for e, h in zip(edges, hit)]
        for (role, M, truth), (_, B, _) in zip(pools(edges, Lo, Fo), pools(boosted, Lo, Fo)):
            mine = {(e[1], e[3]) for e, h in zip(edges, hit) if h and e[2] == role}
            targets = sorted({t for _, t in mine})
            clean_oracle = M.copy()
            for i, j in mine:
                clean_oracle[i, j] = np.nan   # the freak score, removed perfectly
            for m in moved:
                if m == 'oracle':
                    before, after, est = adopted(M), adopted(clean_oracle), None
                else:
                    before, est = METHODS[m](M), METHODS[m](B)
                    after = est
                    agree[m].append(rho(truth, est))
                r0, r1 = ranks_desc(before), ranks_desc(after)
                for t in targets:
                    moved[m].append(int(r0[t] - r1[t]) * (1 if delta > 0 else -1))
                    stolen[m].append(bool(r1[t] <= 3 and r0[t] > 3))
    return {m: dict(places=round(float(np.mean(moved[m])), 2), stolen=round(float(np.mean(stolen[m])), 3),
                    **({'agreement': round(float(np.mean(agree[m])), 3)} if m in agree else {}))
            for m in moved}


def stress(kind, seed=3):
    """Gross outliers (that share of scores shifted +-3) or 25% of dances lost."""
    rng = np.random.default_rng(seed)
    methods = ('adopted', 'polish', 'plain', 'trimmed', 'bias_only')
    rows = {m: [] for m in methods}
    for _ in range(N):
        edges, Lo, Fo = gen(rng, 9, 'laplace')
        if kind == 'unequal':
            keep = rng.random(len(edges) // 2) >= 0.25
            e2 = [(*x[:5], None) for k, x in enumerate(edges) if keep[k // 2]]
        else:
            frac = {'outliers10': 0.10, 'outliers30': 0.30}[kind]
            e2 = [(x[0], x[1], x[2], x[3],
                   float(np.clip(x[4] + rng.choice([-3, 3]), 1, 10)) if rng.random() < frac else x[4], None)
                  for x in edges]
        for role, M, truth in pools(e2, Lo, Fo):
            for m in methods:
                rows[m].append(rho(truth, METHODS[m](M)))
    return {m: round(float(np.mean(v)), 3) for m, v in rows.items()}


def cheating(mode, seed=4):
    """6 dances. mutual: in 20% of dances both partners add 2. halo: 3 randomly
    chosen dancers in each role get a bonus from every rater."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(N):
        edges, Lo, Fo = gen(rng, 6, 'laplace')
        v = [x[4] for x in edges]
        if mode == 'mutual':
            for d in rng.choice(len(v) // 2, len(v) // 10, replace=False):
                v[2 * d] += 2; v[2 * d + 1] += 2
        elif mode != 'clean':
            bonus = float(mode)
            halo = {(role, int(t)) for role in 'LF' for t in rng.choice(20, 3, replace=False)}
            v = [s + bonus if (x[2], x[3]) in halo else s for s, x in zip(v, edges)]
        e2 = [(*x[:4], float(np.clip(s, 1, 10)), None) for s, x in zip(v, edges)]
        out += [rho(truth, adopted(M)) for _, M, truth in pools(e2, Lo, Fo)]
    return round(float(np.mean(out)), 3)


def tandas(world, design, seed=5):
    """9 songs with 9 partners, or 3 tandas of 3 songs with one partner each.
    Each dancer also dances each of the 3 orchestras a bit better or worse."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(N):
        Ls, Lo = make_skills(rng, 20); Fs, Fo = make_skills(rng, 20)
        uL = rng.normal(0, 0.4, (20, 3)); uF = rng.normal(0, 0.4, (20, 3))
        draw = rng.laplace if world == 'harsh' else rng.normal
        sev_L = draw(0, 1.0 if world == 'harsh' else 0.4, 20)
        sev_F = draw(0, 1.0 if world == 'harsh' else 0.4, 20)
        same = design == 'same_partner'
        P = partners(rng, {'six': 6, 'mixed': 9, 'rotating': 9, 'same_partner': 3}[design])
        edges = []
        for r, perm in enumerate(P):
            for li in range(20):
                fi = int(perm[li])
                chem = rng.normal(0, 0.7)
                for song in range(3 if same else 1):
                    o = r if same else r // 3 if design == 'rotating' else r % 3
                    lf = np.clip(5.5 + 0.8 * (Fs[fi] + uF[fi, o]) + 0.4 * Lo[li] + chem + sev_L[li] + rng.normal(0, 0.5, 3), 1, 10)
                    fl = np.clip(5.5 + 0.8 * (Ls[li] + uL[li, o]) + 0.4 * Fo[fi] + chem + sev_F[fi] + rng.normal(0, 0.5, 3), 1, 10)
                    edges.append(('L', li, 'F', fi, float(lf.mean()), None))
                    edges.append(('F', fi, 'L', li, float(fl.mean()), None))
        out += [rho(truth, adopted(M)) for _, M, truth in pools(edges, Lo, Fo)]
    return round(float(np.mean(out)), 3)


def shrinkage(world, seed=6):
    """Lambdas estimated from each festival, against one fixed typical pair."""
    rng = np.random.default_rng(seed)
    lams, own, fixed = [], [], []
    for _ in range(N):
        edges, Lo, Fo = gen(rng, 9, WORLD[world])
        for _, M, truth in pools(edges, Lo, Fo):
            own.append(rho(truth, adopted(M, report=lams)))
            fixed.append(rho(truth, adopted(M, lambdas=(1.3, 0.3))))
    lam = np.median(np.array(lams), axis=0)
    return dict(estimated=round(float(np.mean(own)), 3), fixed=round(float(np.mean(fixed)), 3),
                typical_lambda_skill=round(float(lam[0]), 2), typical_lambda_bias=round(float(lam[1]), 2))


def jobs():
    """(name, function, arguments) for every figure; each has its own seed."""
    for world in WORLD:
        for dances in (9, 6):
            yield f'basic_{world}_{dances}', basic, (world, dances)
    for world, dances in (('harsh', 9), ('harsh', 6), ('fair', 9)):
        for name, delta in (('doting', 3.5), ('evil', -3.5)):
            yield f'boyfriend_{name}_{world}_{dances}', boyfriend, (world, dances, delta)
    yield 'boyfriend_everyone', boyfriend, ('harsh', 9, 3.5, 'everyone')
    for kind in ('outliers10', 'outliers30', 'unequal'):
        yield kind, stress, (kind,)
    for mode in ('clean', 'mutual', '0.5', '1.0'):
        yield f'cheating_{mode}', cheating, (mode,)
    for world in WORLD:
        for design in ('six', 'mixed', 'rotating', 'same_partner'):
            yield f'tanda_{world}_{design}', tandas, (world, design)
        yield f'shrinkage_{world}', shrinkage, (world,)


def main():
    out = {'festivals': N}
    with ProcessPoolExecutor() as pool:      # one job per core
        waiting = {pool.submit(fn, *args): name for name, fn, args in jobs()}
        for done in as_completed(waiting):
            out[waiting[done]] = done.result()
            print(waiting[done], json.dumps(done.result()), flush=True)
    order = ['festivals'] + [name for name, _, _ in jobs()]
    with open('deck_numbers.json', 'w') as f:
        json.dump({k: out[k] for k in order}, f, indent=1)


if __name__ == '__main__':
    main()
