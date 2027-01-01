// Operator: one screen, one big button. Rare fixes live under "Fix something".
import { html, render, AXES, LOW, HIGH, MAX_ROUNDS, cap, other, tag, store, sha, random, net, headers, registerWorker } from './common.js';
import { estimate } from './estimator.js';
import { makePairings } from './pairing.js';

const SESSION = 'jj-operator-session';
const S = {
  session: null, comps: null, comp: null, competitors: [], scores: [],
  busy: false, armed: true, error: '', stale: false, link: null, login: { email: '', password: '' },
  add: { role: 'leader', first: '', last: '' },
  paper: { role: 'leader', number: '', partner: '', round: '', musicality: '', technique: '', teamwork: '' },
  done: '', who: '',
};
try { S.session = JSON.parse(store.get(SESSION)); } catch (e) {}
const set = patch => { Object.assign(S, patch); render(html`<${App} />`, document.getElementById('root')); };

// ---- login ----
function saveSession(d, email) {
  S.session = { access_token: d.access_token, refresh_token: d.refresh_token,
    expires_at: d.expires_at || Math.floor(Date.now() / 1000) + (d.expires_in || 3600), email: email || (S.session && S.session.email) };
  store.set(SESSION, JSON.stringify(S.session));
}
async function auth(path, body, token) {
  const r = await net('/auth/v1/' + path, { method: 'POST', headers: headers(token), body: body ? JSON.stringify(body) : undefined }, 15000);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error_description || data.msg || data.message || 'login failed'), { status: r.status });
  return data;
}
function logout(message) {
  S.session = null; S.comps = null; S.comp = null; store.del(SESSION);
  set({ error: message || '' });
}
let refreshing = null;
function refreshSession() {
  refreshing = refreshing || auth('token?grant_type=refresh_token', { refresh_token: S.session.refresh_token })
    .then(d => saveSession(d))
    .catch(e => {
      // only a real rejection ends the session; a wifi blip must not
      if (![400, 401, 403].includes(e.status)) throw new Error('Connection problem. Try again.');
      logout('Your login expired. Log in again.'); throw new Error('Your login expired. Log in again.');
    })
    .finally(() => { refreshing = null; });
  return refreshing;
}

// ---- database ----
async function api(path, method = 'GET', body, retried) {
  if (!S.session) throw new Error('Not logged in.');
  if (S.session.expires_at * 1000 - Date.now() < 120000) await refreshSession();
  let r;
  try {
    r = await net('/rest/v1/' + path, { method, headers: headers(S.session.access_token, { Prefer: 'return=representation' }), body: body ? JSON.stringify(body) : undefined }, 15000);
  } catch (e) { throw new Error('No connection. Check the wifi, then check the screen before pressing again.'); }
  if (r.status === 401 && !retried) { await refreshSession(); return api(path, method, body, true); }
  if (!r.ok) throw Object.assign(new Error(`The database refused that (${r.status}).`), { status: r.status });
  return r.status === 204 ? null : r.json();
}
async function all(path) { // the database returns at most 1000 rows at a time
  let out = [];
  for (let offset = 0; ; offset += 1000) {
    const page = await api(`${path}&limit=1000&offset=${offset}`);
    out = out.concat(page);
    if (page.length < 1000) return out;
  }
}

let generation = 0; // bumps on every write, so a slow read cannot overwrite a newer screen
async function load(force) {
  const gen = generation;
  const comps = await api('competitions?select=*&order=id.desc');
  const wanted = (S.comp && S.comp.id) || +store.get('jj-operator-comp');
  const comp = comps.find(c => c.id === wanted) || comps.find(c => !c.archived) || comps[0] || null;
  let competitors = [], scores = [];
  if (comp) {
    const [people, rows, voids] = await Promise.all([
      api(`competitors?select=*&competition_id=eq.${comp.id}&order=role,number`),
      all(`scores_v2?select=*&competition_id=eq.${comp.id}&order=id`),
      all('voids?select=score_id&order=id'),
    ]);
    const gone = new Set(voids.map(v => v.score_id));
    competitors = people;
    scores = rows.map(s => ({ ...s, halfVoided: !s.voided && gone.has(s.id), voided: s.voided || gone.has(s.id) }));
  }
  if (!force && gen !== generation) return;
  set({ comps, comp, competitors, scores, stale: false });
}

// State changes only apply if the server still agrees with what this screen shows.
async function patchComp(patch) {
  generation++;
  const c = S.comp;
  let where = 'competitions?id=eq.' + c.id;
  if (['current_round', 'round_open', 'phase'].some(k => k in patch))
    where += `&current_round=eq.${c.current_round}&round_open=eq.${c.round_open}&phase=eq.${c.phase}`;
  const [updated] = await api(where, 'PATCH', patch);
  if (!updated) { await load(true); throw new Error('This changed on another screen. It is refreshed now: check, then press again.'); }
  S.comp = updated;
  S.comps = S.comps.map(x => (x.id === updated.id ? updated : x));
  set({});
}

// Runs one action at a time, shows errors, and locks the big button briefly against double taps.
async function act(fn) {
  if (S.busy) return;
  set({ busy: true, error: '', done: '' });
  const before = state();
  try { await fn(); await load(true); }
  catch (e) { set({ error: e.message }); }
  finally {
    set({ busy: false });
    if (state() !== before) { set({ armed: false }); setTimeout(() => set({ armed: true }), 1500); }
  }
}

// ---- derived ----
function state() {
  const c = S.comp;
  if (!c) return 'none';
  if (c.archived) return 'archived';
  if (c.phase === 'setup' || c.phase === 'checkin') return 'registering';
  if (c.phase === 'live') return c.round_open ? 'scoring' : 'dancing';
  return c.phase; // closed | published
}
const active = role => S.competitors.filter(c => c.active && c.role === role);
const person = (role, n) => S.competitors.find(c => c.role === role && c.number === n);
const live = () => S.scores.filter(s => !s.voided);
const pairingsNow = () => (S.comp && S.comp.pairings) || {};
function progress() {
  const p = pairingsNow()[S.comp.current_round];
  const expected = p && p.pairs
    ? p.pairs.flatMap(([l, f]) => [person('leader', l), person('follower', f)]).filter(x => x && x.active)
    : S.competitors.filter(c => c.active);
  const sent = new Set(live().filter(s => s.round === S.comp.current_round).map(s => s.scorer_id));
  return { total: expected.length, missing: expected.filter(x => !sent.has(x.id)) };
}

let cache = { key: '', rows: [] };
function rankings() {
  const rows = live(), key = S.comp.id + ':' + rows.map(s => s.id).join();
  if (cache.key !== key) {
    const roleOf = Object.fromEntries(S.competitors.map(c => [c.id, c.role]));
    cache = { key, rows: ['leader', 'follower'].flatMap(role => estimate(rows.filter(s => roleOf[s.scorer_id] === role), role)) };
  }
  return cache.rows;
}
function warnings() {
  const out = [], ranked = rankings();
  for (const role of ['leader', 'follower']) {
    const [a, b] = ranked.filter(r => r.role === role);
    if (b && a.score.toFixed(2) === b.score.toFixed(2)) out.push(`${cap(role)}s: first place is a tie (${a.score.toFixed(2)}).`);
  }
  for (const c of S.competitors.filter(x => x.active)) {
    const got = ranked.find(r => r.role === c.role && r.number === c.number);
    if (!got) out.push(`${cap(c.role)} ${c.number} has no scores and is not ranked.`);
    else if (got.scores_received < 3) out.push(`${cap(c.role)} ${c.number} has only ${got.scores_received} score(s).`);
  }
  return out;
}

// ---- the big button ----
const finish = () => patchComp({ phase: 'closed', round_open: false });
async function startRound(round) {
  await load(true); // pair from the current list, not the one on screen a few seconds ago
  if (!active('leader').length || !active('follower').length) throw new Error('Need at least one leader and one follower.');
  const next = makePairings(round, S.competitors, pairingsNow(), S.scores);
  if (next.repeats && round > 1) {
    if (confirm(`No fresh partners left for round ${round}. Finish the competition?`)) await finish();
    return;
  }
  await patchComp({ phase: 'live', current_round: round, dances: round, round_open: false,
    round_started_at: new Date().toISOString(), pairings: { ...pairingsNow(), [round]: next } });
}
const openScoring = () => patchComp({ round_open: true });
async function nextRound() {
  await load(true);
  const { total, missing } = progress();
  if (missing.length && !confirm(`${missing.length} of ${total} have not scored: ${missing.map(x => tag(x.role, x.number)).join(', ')}. Move on anyway?`)) return;
  await startRound(S.comp.current_round + 1);
}
async function finishNow() {
  await load(true);
  const n = S.comp.current_round, { missing } = progress();
  const text = state() === 'dancing' ? `Finish now? Round ${n} has not been scored and nobody will be able to score it.`
    : `Finish after ${n} round(s)?` + (missing.length ? ` ${missing.length} have not scored this round.` : '') + (n < 9 ? ' (About 9 rounds gives reliable results.)' : '');
  if (confirm(text)) await finish();
}
async function publish() {
  await load(true);
  const rows = rankings();
  if (!rows.length) throw new Error('There are no scores to publish.');
  if (!confirm('Publish the results? They appear on the projector.')) return;
  const batch = crypto.randomUUID ? crypto.randomUUID() : random();
  generation++;
  await api('rankings', 'POST', rows.map(r => ({ competition_id: S.comp.id, role: r.role, number: r.number, score: r.score, scores_received: r.scores_received, batch_uuid: batch })));
  await patchComp({ phase: 'published', published_at: new Date().toISOString(), round_open: false });
}

// ---- fix something ----
async function addDancer() {
  const { role, first, last } = S.add;
  if (!first.trim() || !last.trim()) throw new Error('Enter first and last name.');
  await load(true);
  const number = Math.max(0, ...S.competitors.filter(c => c.role === role).map(c => c.number)) + 1;
  const token = random();
  await api('competitors', 'POST', { competition_id: S.comp.id, role, number, name: `${first.trim()} ${last.trim()}`, token_hash: await sha(token), registration: 'paper', checked_in: true });
  set({ add: { role, first: '', last: '' }, done: `Added ${cap(role)} ${number}. Hand them tag ${tag(role, number)}${number > 50 ? ' (handwritten: printed tags stop at 50)' : ''} and score cards.` });
}
async function paperScore() {
  const p = S.paper, round = +p.round || S.comp.current_round;
  const scorer = person(p.role, +p.number), mate = person(other(p.role), +p.partner);
  if (!S.comp.current_round) throw new Error('No round has started yet.');
  if (!scorer) throw new Error(`There is no ${cap(p.role)} ${p.number}.`);
  if (!mate) throw new Error(`There is no ${cap(other(p.role))} ${p.partner}. Check the card.`);
  if (!(Number.isInteger(round) && round >= 1 && round <= S.comp.current_round)) throw new Error(`Round must be 1 to ${S.comp.current_round}.`);
  const scores = {};
  for (const [k, name] of AXES) {
    const v = String(p[k]).trim().replace(',', '.');
    if (v === '' || !(+v >= LOW && +v <= HIGH)) throw new Error(`${name} must be a number from ${LOW} to ${HIGH}.`);
    scores[k] = +v;
  }
  const pair = ((pairingsNow()[round] || {}).pairs || []).find(([l, f]) => (p.role === 'leader' ? l : f) === scorer.number);
  if (pair && pair[p.role === 'leader' ? 1 : 0] !== mate.number &&
    !confirm(`Round ${round} pairings do not put ${tag(scorer.role, scorer.number)} with ${tag(mate.role, mate.number)}. Enter it anyway?`)) return;
  try {
    await api('scores_v2', 'POST', { competition_id: S.comp.id, round, scorer_id: scorer.id, partner_number: mate.number, ...scores, client_uuid: 'manual-' + random() });
  } catch (e) {
    if (e.status === 409) throw new Error(`${tag(scorer.role, scorer.number)} already has a score in round ${round}. Undo it first.`);
    throw e;
  }
  set({ paper: { ...p, number: '', partner: '', musicality: '', technique: '', teamwork: '' }, done: `Entered ${tag(scorer.role, scorer.number)} → ${tag(mate.role, mate.number)}, round ${round}.` });
}
async function undoScore(s) {
  const sc = S.competitors.find(c => c.id === s.scorer_id);
  if (!confirm(`Undo ${sc ? tag(sc.role, sc.number) : '?'}'s score for round ${s.round}? The original is kept on record.`)) return;
  try { await api('voids', 'POST', { score_id: s.id, reason: 'operator' }); }
  catch (e) { if (e.status !== 409) throw e; }
  await api('scores_v2?id=eq.' + s.id, 'PATCH', { voided: true });
}
async function toggleLeft(c) {
  if (c.active && !confirm(`${cap(c.role)} ${c.number} has left? They drop out of the next pairings.`)) return;
  await api('competitors?id=eq.' + c.id, 'PATCH', { active: !c.active });
}
async function newPhone(c) {
  if (!confirm(`Make a new code for ${cap(c.role)} ${c.number}? Their old phone stops working.`)) return;
  const token = random();
  await api('competitors?id=eq.' + c.id, 'PATCH', { token_hash: await sha(token) });
  const url = new URL('index.html', location.href) + `?c=${S.comp.id}&t=${token}`;
  const q = window.qrcode(0, 'M'); q.addData(url); q.make();
  set({ link: { who: tag(c.role, c.number), img: q.createDataURL(6, 8) } });
}
async function newCompetition() {
  const name = (prompt('Name of the new competition:', 'Jack & Jill') || '').trim();
  if (!name) return;
  if (S.comps.some(c => c.name.trim().toLowerCase() === name.toLowerCase())) throw new Error('That name is already used.');
  const [c] = await api('competitions', 'POST', { name, dances: 1, phase: 'checkin' });
  generation++; S.comp = c; store.set('jj-operator-comp', c.id);
}
async function deleteCompetition() {
  if (S.scores.length) throw new Error('It has scores. Archive it instead.');
  if (!confirm(`Delete "${S.comp.name}" and its dancers? This cannot be undone.`)) return;
  await api('competitors?competition_id=eq.' + S.comp.id, 'DELETE');
  await api('competitions?id=eq.' + S.comp.id, 'DELETE');
  generation++; S.comp = null;
}
function download(name, text) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' })); a.download = name; a.click();
}
const fileStem = () => S.comp.name.replace(/\W+/g, '_');
function exportScores() {
  const who = Object.fromEntries(S.competitors.map(c => [c.id, c]));
  download(fileStem() + '_scores.csv', 'round,scorer_role,scorer_number,partner_number,musicality,technique,teamwork,voided\n' +
    S.scores.map(s => [s.round, who[s.scorer_id]?.role, who[s.scorer_id]?.number, s.partner_number, s.musicality, s.technique, s.teamwork, s.voided].join(',')).join('\n'));
}
function exportRankings() {
  const rows = rankings();
  download(fileStem() + '_rankings.csv', 'role,place,number,score,scores_received\n' + ['leader', 'follower'].flatMap(role =>
    rows.filter(r => r.role === role).map((r, i) => [role, i + 1, r.number, r.score, r.scores_received].join(','))).join('\n'));
}

// ---- screens ----
const Field = ({ obj, k, label, mode }) => html`<label>${label}<input inputmode=${mode} value=${S[obj][k]} onInput=${e => set({ [obj]: { ...S[obj], [k]: e.target.value } })} /></label>`;
const Big = ({ label, run }) => html`<button class="big" disabled=${S.busy || !S.armed} onClick=${() => act(run)}>${S.busy ? 'Working…' : label}</button>`;
const Small = ({ label, run }) => html`<button class="wide" disabled=${S.busy} onClick=${() => act(run)}>${label}</button>`;

function Results() {
  const rows = rankings(), names = c => (person(c.role, c.number) || {}).name || '';
  return html`${warnings().length > 0 && html`<div class="warn">${warnings().map(w => html`<div>${w}</div>`)}</div>`}
    ${['leader', 'follower'].map(role => html`<h2>${cap(role)}s</h2><table><tr><th>Place</th><th>Dancer</th><th>Score</th></tr>
      ${rows.filter(r => r.role === role).map((r, i) => html`<tr><td>${i + 1}</td><td>${tag(r.role, r.number)} ${names(r)}</td><td><b>${r.score.toFixed(2)}</b></td></tr>`)}</table>`)}`;
}

function Main() {
  const c = S.comp, st = state(), nl = active('leader').length, nf = active('follower').length;
  if (st === 'registering') return html`
    <h1>${nl} leaders · ${nf} followers</h1><p class="mut">Registration is open. The QR code is on the projector.</p>
    <${Big} label="Start round 1" run=${() => startRound(1)} />
    <div class="two roster">${['leader', 'follower'].map(r => html`<div>${active(r).map(x => html`<div>${tag(r, x.number)} ${x.name || ''}</div>`)}</div>`)}</div>`;
  if (st === 'dancing') {
    const p = pairingsNow()[c.current_round];
    return html`<p class="mut">Round ${c.current_round} · dancing</p><h1>${p ? p.pairs.length : 0} ${p && p.pairs.length === 1 ? 'pair' : 'pairs'} on the floor</h1>
      ${p && p.sit.length > 0 && html`<p>Sitting out: ${p.sit.map(([r, n]) => tag(r, n)).join(', ')}</p>`}
      <p class="mut">Press when the song ends.</p>
      <${Big} label="Open scoring" run=${openScoring} />
      <${Small} label="Finish competition" run=${finishNow} />
      ${p && html`<div class="chips">${p.pairs.map(([l, f]) => html`<span>${tag('leader', l)} + ${tag('follower', f)}</span>`)}</div>`}`;
  }
  if (st === 'scoring') {
    const { total, missing } = progress();
    const p = pairingsNow()[c.current_round], out = new Set(missing.map(x => x.id));
    const everyone = p ? p.pairs.flatMap(([l, f]) => [person('leader', l), person('follower', f)]).filter(x => x && x.active) : S.competitors.filter(x => x.active);
    return html`<p class="mut">Round ${c.current_round} · scoring open</p>
      <h1>${total - missing.length} of ${total} in</h1>
      <p>${missing.length ? 'Waiting for ' + missing.map(x => tag(x.role, x.number)).join(', ') : 'Everyone has scored.'}</p>
      ${c.current_round < MAX_ROUNDS && html`<${Big} label=${'Start round ' + (c.current_round + 1)} run=${nextRound} />`}
      <${Small} label="Finish competition" run=${finishNow} />
      <div class="chips">${everyone.map(x => html`<span class=${out.has(x.id) ? 'waiting' : 'in'}>${tag(x.role, x.number)}${out.has(x.id) ? '' : ' ✓'}</span>`)}</div>`;
  }
  if (st === 'closed') return html`<p class="mut">Finished after ${c.current_round} round(s)</p><h1>Check, then publish</h1>
    <${Big} label="Publish results" run=${publish} />
    <${Small} label="Reopen scoring for the last round" run=${() => patchComp({ phase: 'live', round_open: true })} />
    <${Results} />`;
  return html`<p class="mut">${st === 'published' ? 'Results are on the projector' : 'Archived'}</p><h1>Done</h1>
    <button class="big" onClick=${exportScores}>Save scores (CSV)</button>
    <button class="wide" onClick=${exportRankings}>Save results (CSV)</button>
    ${st === 'published' && html`<${Small} label="Correct something and publish again" run=${() => patchComp({ phase: 'closed' })} />`}
    <${Small} label=${st === 'archived' ? 'Unarchive' : 'Archive'} run=${() => patchComp(st === 'archived' ? { archived: false, phase: c.published_at ? 'published' : 'closed' } : { archived: true, phase: 'archived' })} />
    <${Results} />`;
}

function Fix() {
  const st = state(), open = st === 'registering' || st === 'dancing' || st === 'scoring';
  const editable = open || st === 'closed';
  const who = S.competitors.find(c => c.id === +S.who) || S.competitors[0];
  const byId = Object.fromEntries(S.competitors.map(c => [c.id, c]));
  return html`<h2>Fix something</h2>
    ${open && html`<details><summary>Add a dancer without a phone</summary>
      <div class="two">${['leader', 'follower'].map(r => html`<button class=${r + (S.add.role === r ? ' on' : '')} onClick=${() => set({ add: { ...S.add, role: r } })}>${cap(r)}</button>`)}</div>
      <form onSubmit=${e => { e.preventDefault(); act(addDancer); }}><${Field} obj="add" k="first" label="First name" /><${Field} obj="add" k="last" label="Last name" />
      <button class="wide" type="submit" disabled=${S.busy}>Add</button></form></details>`}
    ${editable && S.comp.current_round > 0 && html`<details><summary>Enter a paper score card</summary>
      <div class="two">${['leader', 'follower'].map(r => html`<button class=${r + (S.paper.role === r ? ' on' : '')} onClick=${() => set({ paper: { ...S.paper, role: r } })}>Card from a ${r}</button>`)}</div>
      <form onSubmit=${e => { e.preventDefault(); act(paperScore); }}>
      <label>Round<input inputmode="numeric" value=${S.paper.round} placeholder=${S.comp.current_round} onInput=${e => set({ paper: { ...S.paper, round: e.target.value } })} /></label>
      <div class="two"><${Field} obj="paper" k="number" label="Their number" mode="numeric" /><${Field} obj="paper" k="partner" label="Partner number" mode="numeric" /></div>
      ${AXES.map(([k, n]) => html`<${Field} obj="paper" k=${k} label=${n + ' (1 to 10)'} mode="decimal" />`)}
      <button class="wide" type="submit" disabled=${S.busy}>Enter score</button></form></details>`}
    ${editable && S.scores.length > 0 && html`<details><summary>Undo a score</summary>
      <table><tr><th>Rnd</th><th>Who</th><th>Gave</th><th></th></tr>
      ${S.scores.slice().reverse().map(s => html`<tr class=${s.voided && !s.halfVoided ? 'voided' : ''}><td>${s.round}</td>
        <td>${byId[s.scorer_id] ? tag(byId[s.scorer_id].role, byId[s.scorer_id].number) : '?'} → ${s.partner_number}</td>
        <td>${s.musicality} / ${s.technique} / ${s.teamwork}</td>
        <td>${(!s.voided || s.halfVoided) && html`<button disabled=${S.busy} onClick=${() => act(() => undoScore(s))}>Undo</button>`}</td></tr>`)}</table></details>`}
    ${editable && who && html`<details><summary>Someone left, or changed phone</summary>
      <select value=${who.id} onChange=${e => set({ who: e.target.value, link: null })}>
        ${S.competitors.map(c => html`<option value=${c.id}>${tag(c.role, c.number)} ${c.name || ''}${c.active ? '' : ' (left)'}</option>`)}</select>
      <${Small} label=${who.active ? 'They left' : 'They are back'} run=${() => toggleLeft(who)} />
      <${Small} label="New code for their phone" run=${() => newPhone(who)} />
      ${S.link && html`<div class="card center"><p>Scan with ${S.link.who}'s phone. Shown once.</p><img alt="QR code" src=${S.link.img} style="max-width:100%" />
        <button class="wide" onClick=${() => set({ link: null })}>Done</button></div>`}</details>`}
    ${st === 'dancing' && html`<details><summary>Shuffle this round's pairs again</summary>
      <${Small} label="Shuffle again" run=${() => startRound(S.comp.current_round)} /></details>`}`;
}

function App() {
  if (!S.session) return html`<main><h1>Operator login</h1>
    <form onSubmit=${e => { e.preventDefault(); const { email, password } = S.login; set({ login: { email, password: '' } });
      act(async () => { saveSession(await auth('token?grant_type=password', { email: email.trim(), password }), email.trim()); }); }}>
      <label>Email<input type="email" autocomplete="username" value=${S.login.email} onInput=${e => set({ login: { ...S.login, email: e.target.value } })} /></label>
      <label>Password<input type="password" autocomplete="current-password" value=${S.login.password} onInput=${e => set({ login: { ...S.login, password: e.target.value } })} /></label>
      <button class="big" type="submit" disabled=${S.busy}>Log in</button></form>
    ${S.error && html`<div class="err">${S.error}</div>`}</main>`;
  if (!S.comps) return html`<main><p class="center">Loading…</p>${S.error && html`<div class="err">${S.error}</div>`}
    <button class="link" onClick=${() => logout()}>Log out</button></main>`;
  const c = S.comp;
  return html`<main class="operator">
    <header>${S.comps.length > 0 && html`<select aria-label="Competition" value=${c.id} disabled=${S.busy} onChange=${e => { const id = +e.target.value; generation++; S.comp = S.comps.find(x => x.id === id); store.set('jj-operator-comp', id); act(async () => {}); }}>
      ${S.comps.map(x => html`<option value=${x.id}>${x.name}${x.archived ? ' (archived)' : ''}</option>`)}</select>`}
      ${c && html`<a href=${'display.html?c=' + c.id} target="_blank" rel="noopener">Open the projector screen ↗</a>`}</header>
    <section class="night">
    ${S.stale && html`<div class="err">Connection lost. What you see may be out of date.</div>`}
    ${S.error && html`<div class="err" role="alert">${S.error}</div>`}
    ${S.done && html`<div class="warn" role="status">${S.done}</div>`}
    ${c ? html`<${Main} />` : html`<h1>No competition yet</h1><${Big} label="Create one" run=${newCompetition} />`}
    </section>
    <aside>
    ${c && html`<${Fix} />`}
    <details><summary>Competitions and login</summary>
      ${c && html`<${Small} label="New competition" run=${newCompetition} />
        <button class="wide" onClick=${exportScores}>Save scores (CSV)</button>
        <${Small} label="Delete this competition (only if empty)" run=${deleteCompetition} />`}
      <button class="wide" onClick=${() => { auth('logout', null, S.session.access_token).catch(() => {}); logout(); }}>Log out ${S.session.email || ''}</button>
    </details>
    </aside>
  </main>`;
}

set({});
setInterval(() => {
  if (!S.session || S.busy) return;
  load().catch(e => set(S.comps ? { stale: true } : { error: e.message }));
}, 4000);
if (S.session) load().catch(e => set({ error: e.message }));
registerWorker();
