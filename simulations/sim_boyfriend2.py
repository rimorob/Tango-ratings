"""Boyfriend scenario, realistic prevalence + trimming decomposition.

Prevalence variants (doting +3.5 / evil -3.5):
  infield10     10% of dancers have a partner in the opposite pool;
                the boost lands only if they actually draw each other
                (every time they meet).
  guaranteed10  10% of dancers receive one boosted score.
  guaranteed100 every dancer receives one boosted score (stress test).

Decomposition estimators (9 dances):
  plain       average of all 9
  random7     average of a random 7 of 9 (pure cost of fewer scores)
  trimmed     drop highest + lowest, average 7
  oracle      drop the boyfriend's score(s) + random others to total 2
              dropped (perfect freak removal, same count as trimmed)
  ridge       bias correction, no softening
  recommended ridge + Huber
Metrics: Spearman; boosted dancers' rank displacement
(true rank - estimated rank, positive = flattered);
P(boosted dancer announced top 3 while true rank > 5).
"""
import numpy as np, json
from sim import arrays_for_role, eval_est, est_naive, est_als
from sim_trim import est_huber_als
from sim_boyfriend import gen, est_trimmed


def ranks_desc(x):
    order = np.argsort(-x)
    r = np.empty(len(x), int)
    r[order] = np.arange(1, len(x) + 1)
    return r


def apply_scenario(rng, edges, scen, delta):
    """Return (edges6, boosted_cells) where boosted_cells maps
    target role -> set of (rater_idx, target_idx) shifted cells,
    and boosted targets per role."""
    e = [list(x) for x in edges]
    cells = {'L': set(), 'F': set()}
    if scen == 'clean':
        pass
    elif scen == 'infield10':
        # 2 followers with distinct leader boyfriends, 2 leaders with
        # distinct follower girlfriends
        pairs = []
        fol = rng.choice(20, 2, replace=False)
        lead = rng.choice(20, 2, replace=False)
        for f, l in zip(fol, lead):
            pairs.append(('L', int(l), 'F', int(f)))
        lead2 = rng.choice(20, 2, replace=False)
        fol2 = rng.choice(20, 2, replace=False)
        for l, f in zip(lead2, fol2):
            pairs.append(('F', int(f), 'L', int(l)))
        pairset = set(pairs)
        for x in e:
            if (x[0], x[1], x[2], x[3]) in pairset:
                x[4] = float(np.clip(x[4] + delta, 1, 10))
                cells[x[2]].add((x[1], x[3]))
    elif scen in ('guaranteed10', 'guaranteed100'):
        k = 2 if scen == 'guaranteed10' else 20
        for role in ('L', 'F'):
            targets = rng.choice(20, k, replace=False)
            for ti in targets:
                idx = [j for j, x in enumerate(e) if x[2] == role and x[3] == ti]
                j = idx[rng.integers(len(idx))]
                e[j][4] = float(np.clip(e[j][4] + delta, 1, 10))
                cells[role].add((e[j][1], int(ti)))
    edges6 = [(x[0], x[1], x[2], x[3], x[4], None) for x in e]
    boosted = {role: sorted({t for (_, t) in cells[role]}) for role in ('L', 'F')}
    return edges6, cells, boosted


def est_random_k(M, rng, drop=2):
    out = np.empty(M.shape[1])
    for j in range(M.shape[1]):
        v = M[:, j]
        v = v[~np.isnan(v)]
        keep = rng.choice(len(v), len(v) - drop, replace=False)
        out[j] = v[keep].mean()
    return out


def est_oracle(M, rng, boosted_cells):
    """Drop boosted cells plus random others, 2 dropped per dancer total."""
    out = np.empty(M.shape[1])
    for j in range(M.shape[1]):
        rows = [i for i in range(M.shape[0]) if not np.isnan(M[i, j])]
        bad = [i for i in rows if (i, j) in boosted_cells]
        rest = [i for i in rows if i not in bad]
        n_extra = max(0, 2 - len(bad))
        extra = list(rng.choice(rest, min(n_extra, len(rest)), replace=False)) if n_extra else []
        keep = [i for i in rows if i not in bad and i not in extra]
        out[j] = M[keep, j].mean()
    return out


SCENARIOS = [('clean', 0.0), ('doting_infield10', 3.5), ('evil_infield10', -3.5),
             ('doting_guaranteed10', 3.5), ('evil_guaranteed10', -3.5),
             ('doting_guaranteed100', 3.5), ('evil_guaranteed100', -3.5)]


def run(world, rounds, methods, reps=200, seed=29):
    rng = np.random.default_rng(seed)
    agg = {s: {m: [] for m in methods} for s, _ in SCENARIOS}
    disp = {s: {m: [] for m in methods} for s, _ in SCENARIOS}
    steal = {s: {m: [] for m in methods} for s, _ in SCENARIOS}
    nboost = {s: [] for s, _ in SCENARIOS}
    for _ in range(reps):
        edges, Lo, Fo = gen(rng, rounds, world)
        for scen, delta in SCENARIOS:
            key = scen.split('_', 1)[1] if '_' in scen else scen
            e2, cells, boosted = apply_scenario(rng, edges, key, delta)
            nboost[scen].append(len(boosted['L']) + len(boosted['F']))
            for role, truth in (('L', Lo), ('F', Fo)):
                M = arrays_for_role(e2, role, 20, 20)
                tr = ranks_desc(truth)
                ests = {}
                if 'plain' in methods: ests['plain'] = est_naive(M)
                if 'random7' in methods: ests['random7'] = est_random_k(M, rng)
                if 'trimmed' in methods: ests['trimmed'] = est_trimmed(M)
                if 'oracle' in methods: ests['oracle'] = est_oracle(M, rng, cells[role])
                if 'ridge' in methods: ests['ridge'] = est_als(M)[0]
                if 'recommended' in methods: ests['recommended'] = est_huber_als(M)
                for m, est in ests.items():
                    agg[scen][m].append(eval_est(truth, est)['spearman'])
                    er = ranks_desc(est)
                    for t in boosted[role]:
                        disp[scen][m].append(int(tr[t] - er[t]))
                        steal[scen][m].append(int(er[t] <= 3 and tr[t] > 5))
    out = {}
    for scen, _ in SCENARIOS:
        out[scen] = {'mean_boosted_dancers': round(float(np.mean(nboost[scen])), 2)}
        for m in methods:
            out[scen][m] = dict(
                spearman=round(float(np.mean(agg[scen][m])), 3),
                displacement=round(float(np.mean(disp[scen][m])), 2) if disp[scen][m] else None,
                steal_podium=round(float(np.mean(steal[scen][m])), 3) if steal[scen][m] else None)
    return out


if __name__ == '__main__':
    results = {}
    full = ['plain', 'random7', 'trimmed', 'oracle', 'ridge', 'recommended']
    head = ['plain', 'trimmed', 'recommended']
    for label, world, rounds, methods in [
            ('harsh_9d', 'laplace', 9, full),
            ('harsh_6d', 'laplace', 6, head),
            ('fair_9d', 'normal', 9, head)]:
        results[label] = run(world, rounds, methods)
        print(f'\n== {label} ==')
        for scen, row in results[label].items():
            print(scen, 'boosted~', row['mean_boosted_dancers'],
                  {m: row[m]['spearman'] for m in methods})
            print('   displacement', {m: row[m]['displacement'] for m in methods},
                  'steal', {m: row[m]['steal_podium'] for m in methods})
    with open('results_boyfriend2.json', 'w') as f:
        json.dump(results, f, indent=2)
