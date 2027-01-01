// Projector: follows the competition by itself. One thing on screen at a time.
import { html, render, AXES, cap, tag, anonGet, published, standings, registerWorker } from './common.js';

const cId = new URLSearchParams(location.search).get('c') || '';
const S = { comp: null, people: [], results: [], qr: '', note: '', page: 0 };
const set = patch => { Object.assign(S, patch); render(html`<${App} />`, document.getElementById('root')); };

let polling = false;
async function poll() {
  if (polling) return;
  polling = true;
  try {
    const [comp] = await anonGet(`competitions?select=name,current_round,round_open,phase,pairings&id=eq.${cId}`);
    if (!comp) return set({ comp: null, note: 'Competition not found. Open the projector from the operator screen.' });
    const patch = { comp, note: '' };
    if (comp.phase === 'setup' || comp.phase === 'checkin')
      patch.people = await anonGet(`competitors?select=role&competition_id=eq.${cId}&active=eq.true`);
    if (comp.phase === 'published') patch.results = await published(cId);
    else patch.page = 0;
    set(patch);
  } catch (e) { /* keep the last good picture; try again shortly */ }
  finally { polling = false; }
}

// Largest layout in which all n pairs fit the screen.
function fit(n) {
  const w = innerWidth - 40, h = innerHeight - 190;
  let best = { cols: 1, size: 12 };
  for (let cols = 1; cols <= 10; cols++) {
    const rows = Math.ceil(n / cols), size = Math.min(w / cols / 6.2, h / rows / 1.7);
    if (size > best.size) best = { cols, size };
  }
  return best;
}

const ROLES = ['leader', 'follower'];
const byRole = make => html`<div class="cols">${ROLES.map(role => html`<div class=${'col ' + role}><h2>${cap(role)}s</h2>${make(role)}</div>`)}</div>`;

const nameOf = (role, number) => S.results.find(r => r.role === role && r.number === number)?.details?.name || '';
// The top three, then anyone the scores cannot separate from third place.
const Podium = ({ role }) => {
  const all = standings(S.results, role), near = n => S.results.find(r => r.role === role && r.number === n)?.details?.near;
  const top = all.filter(r => r.place <= 3), close = all.filter(r => r.place > 3 && near(r.number));
  const line = (r, place) => html`<tr><td>${place}</td><td><b>${nameOf(role, r.number) || `${cap(role)} ${r.number}`}</b></td><td class="score">${r.score}</td></tr>`;
  // blank rows keep the two columns, and so the two plots, level with each other
  const shown = x => standings(S.results, x).filter(r => r.place <= 3 || S.results.find(y => y.role === x && y.number === r.number)?.details?.near).length;
  const blank = Math.max(0, Math.max(...ROLES.map(shown)) - top.length - close.length);
  return html`<table class=${close.length > 2 ? 'podium long' : 'podium'}>${top.map(r => line(r, r.place))}
    ${close.map((r, i) => html`<tr class="runner">
      ${i === 0 && html`<td class="side" rowspan=${close.length}>runners<br />up</td>`}
      <td><b>${nameOf(role, r.number) || `${cap(role)} ${r.number}`}</b></td><td class="score">${r.score}</td></tr>`)}
    ${Array.from({ length: blank }, () => html`<tr class="blank"><td></td><td><b>\u00a0</b></td><td></td></tr>`)}</table>`;
};

// Everyone, best first. Only the people already named on the first screen have names here.
const Table = ({ role }) => {
  const all = standings(S.results, role), near = n => S.results.find(r => r.role === role && r.number === n)?.details?.near;
  const runners = all.filter(r => r.place > 3 && near(r.number));
  return html`<table class="everyone">${all.map(r => {
    const runner = runners.includes(r);
    return html`<tr class=${r.place <= 3 ? 'top' : runner ? 'runner' : ''}>
      <td>${r.place <= 3 ? r.place : ''}</td>
      <td>${nameOf(role, r.number) || `${cap(role)} ${r.number}`}${runner && html` <small>runner up</small>`}</td>
      <td class="score">${r.score}</td></tr>`;
  })}</table>`;
};

// One name when the lead is clear, otherwise the three nearest.
const Categories = ({ role }) => html`<div class="cats">${AXES.map(([axis, label]) => {
  const rows = S.results.filter(r => r.role === role && r.details)
    .map(r => ({ number: r.number, ...r.details.axes[axis] })).sort((a, b) => b.score - a.score);
  if (!rows.length) return null;
  const winner = rows[0].solo;
  return html`<div><h3>${label}${!winner && html` <small>too close to call</small>`}</h3>
    <p class=${winner ? 'who' : 'who tied'}>${rows.slice(0, winner ? 1 : 3).map(r => html`<span><b>${nameOf(role, r.number) || `${cap(role)} ${r.number}`}</b></span>`)}</p></div>`;
})}</div>`;

// Every overall score, best first, with its 95% range.
function Scree({ role }) {
  const rows = S.results.filter(r => r.role === role).map(r => ({ number: r.number, score: Number(r.score), half: r.details ? 1.96 * r.details.se : 0 }))
    .sort((a, b) => b.score - a.score);
  if (!rows.length) return null;
  const all = S.results.map(r => ({ score: Number(r.score), half: r.details ? 1.96 * r.details.se : 0 }));
  // both roles share one scale, so the two plots can be compared
  const lo = Math.max(1, Math.floor(Math.min(...all.map(r => r.score - r.half))));
  const hi = Math.min(10, Math.ceil(Math.max(...all.map(r => r.score + r.half))));
  const W = 900, H = 400, L = 40, B = 40, x = i => L + (i + 0.5) * (W - L) / rows.length;
  const y = v => 10 + (hi - Math.min(hi, Math.max(lo, v))) * (H - B - 10) / Math.max(hi - lo, 1);
  const size = Math.min(20, (W - L) / rows.length / 2.1);
  return html`<svg class="scree" viewBox=${`0 0 ${W} ${H}`}>
    ${Array.from({ length: hi - lo + 1 }, (_, k) => lo + k).map(v => html`<g><line class="rule" x1=${L} x2=${W} y1=${y(v)} y2=${y(v)} />
      <text class="axis" x=${L - 8} y=${y(v) + 6} text-anchor="end">${v}</text></g>`)}
    <polyline class="trend" points=${rows.map((r, i) => `${x(i)},${y(r.score)}`).join(' ')} />
    ${rows.map((r, i) => html`<g>${r.half > 0 && html`<path class="bar" d=${`M${x(i)} ${y(r.score + r.half)}V${y(r.score - r.half)}M${x(i) - 5} ${y(r.score + r.half)}h10M${x(i) - 5} ${y(r.score - r.half)}h10`} />`}
      <circle class="dot" cx=${x(i)} cy=${y(r.score)} r="6" />
      <text x=${x(i)} y=${H - 10} text-anchor="middle" style=${`font-size:${size}px`}>${tag(role, r.number)}</text></g>`)}
  </svg>`;
}

// The operator steps through the screens at the projector: click, space or arrow keys.
function pages() {
  const extra = S.results.some(r => r.details);
  // leaders and followers are separate competitions: one column each, never one list
  return [['Results', () => byRole(role => html`<${Podium} role=${role} /><${Categories} role=${role} /><${Scree} role=${role} />`),
      extra ? 'Bars show the 95% range. Where bars overlap, the order is not certain.' : ''],
    ['All scores', () => byRole(role => html`<${Table} role=${role} />`)]];
}
const turn = by => { const n = pages().length; set({ page: Math.min(n - 1, Math.max(0, S.page + by)) }); };

function Results() {
  const all = pages(), [title, Body, note] = all[Math.min(S.page, all.length - 1)];
  // the longest list sets the type size, so that it still fits the screen
  const count = role => standings(S.results, role);
  const rows = Math.max(4, ...ROLES.map(role => count(role)
    .filter(r => r.place <= 3 || S.results.find(x => x.role === role && x.number === r.number)?.details?.near).length));
  const everyone = Math.max(8, ...ROLES.map(role => count(role).length));
  return html`<div class=${'results-screen ' + (title === 'Results' ? `winners${rows > 6 ? ' long' : ''}` : 'full')} style=${`--rows:${rows};--all:${everyone}`} onClick=${() => set({ page: (S.page + 1) % all.length })}>
    <h1>${title}</h1><${Body} />${note && html`<p>${note}</p>`}</div>`;
}

function App() {
  const c = S.comp;
  if (!c) return html`<h1>${S.note || 'Connecting…'}</h1>`;
  if (c.phase === 'published' && S.results.length) return html`<${Results} />`;
  if (c.phase === 'closed' || c.phase === 'archived' || c.phase === 'published') return html`<h1>Thank you for dancing!</h1><p>Results coming up.</p>`;
  if (c.phase !== 'live') return html`<h1>Scan to join</h1><img class="qr" alt="Registration QR code" src=${S.qr} />
    <h2>${S.people.filter(p => p.role === 'leader').length} leaders · ${S.people.filter(p => p.role === 'follower').length} followers</h2>
    <p>No phone? See the operator.</p>`;
  const p = (c.pairings || {})[c.current_round];
  const { cols, size } = fit(p ? p.pairs.length : 1);
  return html`<h1>${c.round_open ? 'Score your partner now' : `Round ${c.current_round}: find your partner`}</h1>
    ${p && html`<div class="grid" style=${`grid-template-columns:repeat(${cols},1fr);font-size:${size}px`}>
      ${p.pairs.map(([l, f]) => html`<div class="pair"><span class="leader">${tag('leader', l)}</span><span class="follower">${tag('follower', f)}</span></div>`)}</div>
      ${p.sit.length > 0 && html`<p>Sitting out: ${p.sit.map(([r, n]) => tag(r, n)).join(', ')}</p>`}`}`;
}

set({});
if (!/^\d+$/.test(cId)) set({ note: 'Open the projector from the operator screen.' });
else {
  const q = window.qrcode(0, 'M');
  q.addData(new URL('index.html', location.href) + `?c=${cId}&register=1`); q.make();
  S.qr = q.createDataURL(10, 10);
  poll(); setInterval(poll, 4000);
  addEventListener('resize', () => set({}));
  addEventListener('keydown', e => {
    if (!S.comp || S.comp.phase !== 'published' || !S.results.length) return;
    if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter'].includes(e.key)) turn(1);
    else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(e.key)) turn(-1);
    else return;
    e.preventDefault();
  });
}
registerWorker();
