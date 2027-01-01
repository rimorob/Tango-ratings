// Projector: follows the competition by itself. One thing on screen at a time.
import { html, render, cap, tag, anonGet, published, standings, registerWorker } from './common.js';

const cId = new URLSearchParams(location.search).get('c') || '';
const S = { comp: null, people: [], results: [], qr: '', note: '' };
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

function Results() {
  return html`<h1>Results</h1><div class="cols">${['leader', 'follower'].map(role =>
    html`<div class=${'col ' + role}><h2>${cap(role)}s</h2><table>${standings(S.results, role).slice(0, 10).map(r =>
      html`<tr><td>${r.place}</td><td>${cap(role)} ${r.number}</td><td class="score">${r.score}</td></tr>`)}</table></div>`)}</div>`;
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
}
registerWorker();
