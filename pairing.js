// Random partners each round: no repeats while possible, sit-outs rotate fairly.
const shuffle = x => {
  x = x.slice();
  for (let i = x.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [x[i], x[j]] = [x[j], x[i]]; }
  return x;
};

// What happened in rounds before `round`.
function history(round, competitors, pairings, scores) {
  const seen = new Set(), sit = {}, danced = {};
  for (const [r, p] of Object.entries(pairings)) {
    if (r === '_byes' || +r >= round || !p) continue;
    for (const [l, f] of p.pairs || []) {
      seen.add(l + '-' + f);
      danced['leader' + l] = (danced['leader' + l] || 0) + 1;
      danced['follower' + f] = (danced['follower' + f] || 0) + 1;
    }
    for (const [role, n] of p.sit || []) sit[role + n] = (sit[role + n] || 0) + 1;
  }
  // scores also reveal who actually danced together
  for (const s of scores) {
    if (s.voided || s.round >= round) continue;
    const sc = competitors.find(c => c.id === s.scorer_id);
    if (sc) seen.add(sc.role === 'leader' ? sc.number + '-' + s.partner_number : s.partner_number + '-' + sc.number);
  }
  return { seen, sit, danced };
}

export function makePairings(round, competitors, pairings, scores) {
  const active = competitors.filter(c => c.active);
  const L = active.filter(c => c.role === 'leader').map(c => c.number);
  const F = active.filter(c => c.role === 'follower').map(c => c.number);
  const { seen, sit, danced } = history(round, competitors, pairings, scores);
  // Who sits when roles are unequal, in order: never the same person twice running if anyone
  // else can; nobody in their first round; then whoever has sat out the smallest share.
  const prev = pairings[round - 1], satLast = new Set(((prev && prev.sit) || []).map(([r, n]) => r + n));
  const total = o => Object.values(o).reduce((a, b) => a + b, 0);
  const share = total(sit) / Math.max(1, total(sit) + total(danced));
  const pick = (nums, role, k) => {
    const load = n => ((sit[role + n] || 0) + share) / ((sit[role + n] || 0) + (danced[role + n] || 0) + 1);
    const isNew = n => round > 1 && !(sit[role + n] || danced[role + n]);
    const order = shuffle(nums).sort((x, y) => (satLast.has(role + x) - satLast.has(role + y)) || (isNew(x) - isNew(y)) ||
      (load(x) - load(y)) || ((danced[role + y] || 0) - (danced[role + x] || 0)));
    return { sitOut: order.slice(0, k), dance: order.slice(k), order };
  };
  const l = pick(L, 'leader', Math.max(0, L.length - F.length));
  const f = pick(F, 'follower', Math.max(0, F.length - L.length));
  // augmenting paths find a zero-repeat matching whenever one exists
  const match = {};
  const assign = (a, visited) => {
    for (const b of shuffle(f.dance)) {
      if (seen.has(a + '-' + b) || visited.has(b)) continue;
      visited.add(b);
      if (match[b] === undefined || assign(match[b], visited)) { match[b] = a; return true; }
    }
    return false;
  };
  let pairs, sitting = [l.sitOut, f.sitOut];
  const found = () => Object.entries(match).map(([b, a]) => [a, +b]);
  if (shuffle(l.dance).every(a => assign(a, new Set()))) pairs = found();
  else {
    // The preferred sit-outs may be what blocks a full round. Take as many couples as can dance
    // without a repeat, trying those who should dance first; everyone else sits out.
    const bigL = L.length >= F.length, big = (bigL ? l : f).order.slice().reverse(), small = (bigL ? f : l).order.slice().reverse();
    const taken = {};
    const seek = (x, visited) => {
      for (const y of small) {
        if (seen.has(bigL ? x + '-' + y : y + '-' + x) || visited.has(y)) continue;
        visited.add(y);
        if (taken[y] === undefined || seek(taken[y], visited)) { taken[y] = x; return true; }
      }
      return false;
    };
    for (const x of big) seek(x, new Set());
    pairs = Object.entries(taken).map(([y, x]) => (bigL ? [x, +y] : [+y, x]));
    sitting = [L.filter(n => !pairs.some(p => p[0] === n)), F.filter(n => !pairs.some(p => p[1] === n))];
  }
  pairs.sort((x, y) => x[0] - y[0]);
  return { pairs, sit: [...sitting[0].map(n => ['leader', n]), ...sitting[1].map(n => ['follower', n])], at: new Date().toISOString() };
}

// A round is worth dancing only if at least half of the possible couples get a new partner.
export function enough(competitors) {
  const n = role => competitors.filter(c => c.active && c.role === role).length;
  return Math.max(1, Math.ceil(Math.min(n('leader'), n('follower')) / 2));
}
// How many worthwhile rounds can still be drawn from `round` on, counting up to `want`.
// Draws are random, so look at several possible futures and take the best.
export function roundsLeft(round, competitors, pairings, scores, want = 3, tries = 30) {
  const need = enough(competitors);
  let best = 0;
  for (let t = 0; t < tries && best < want; t++) {
    const future = { ...pairings };
    let count = 0;
    while (count < want) {
      const next = makePairings(round + count, competitors, future, scores);
      if (next.pairs.length < need) break;
      future[round + count] = next;
      count++;
    }
    best = Math.max(best, count);
  }
  return best;
}
