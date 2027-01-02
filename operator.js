// Operator: one screen, one big button. Rare fixes live under "Fix something".
import { html, render, AXES, LOW, HIGH, MAX_ROUNDS, cap, other, tag, store, sha, random, net, headers, registerWorker, standings } from './common.js';
import { estimate, details } from './estimator.js';
import { makePairings, enough, roundsLeft } from './pairing.js';
import { printReport } from './report.js';

const SESSION = 'jj-operator-session';
const S = {
  session: null, comps: null, comp: null, competitors: [], scores: [],
  busy: false, armed: true, error: '', stale: false, link: null, login: { email: '', password: '' },
  add: { role: 'leader', first: '', last: '' },
  done: '', who: '', sheet: false, sheetRound: 0, edits: {},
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
  if (!r.ok) {
    const detail = ((await r.json().catch(() => null)) || {}).message || '';
    throw Object.assign(new Error(`The database refused that (${r.status}).`), { status: r.status, detail });
  }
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
      all(`competitors?select=*&competition_id=eq.${comp.id}&order=role,number`),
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
const leavingList = round => (pairingsNow()[round] || {}).leaving || [];
const isLeaving = (c, round = S.comp.current_round) => leavingList(round).some(([r, n]) => r === c.role && n === c.number);
function progress(round = S.comp.current_round) {
  const p = pairingsNow()[round];
  const out = byes(round).map(String);
  const expected = p && p.pairs
    ? p.pairs.filter(x => !out.includes(String(x))).flatMap(([l, f]) => [person('leader', l), person('follower', f)]).filter(x => x && x.active)
    : S.competitors.filter(c => c.active);
  const sent = new Set(live().filter(s => s.round === round).map(s => s.scorer_id));
  // a dancer who is leaving may still send, but nothing waits for it
  const needed = expected.filter(x => sent.has(x.id) || !isLeaving(x, round));
  return { total: needed.length, missing: needed.filter(x => !sent.has(x.id)) };
}
// One round may be left with cards still to type in; this is it, if any.
function owed() {
  const round = S.comp.current_round - 1;
  const missing = round >= 1 ? progress(round).missing : [];
  return missing.length ? { round, missing } : null;
}
const tags = list => list.map(x => tag(x.role, x.number)).join(', ');

let cache = { key: '', rows: [] };
function rankings() {
  const rows = live().filter(s => !excused(s)), key = S.comp.id + ':' + rows.map(s => s.id).join();
  if (cache.key !== key) {
    const roleOf = Object.fromEntries(S.competitors.map(c => [c.id, c.role]));
    cache = { key, rows: ['leader', 'follower'].flatMap(role => estimate(rows.filter(s => roleOf[s.scorer_id] === role), role)) };
  }
  return cache.rows;
}
function resultDetails() {
  const roleOf = Object.fromEntries(S.competitors.map(c => [c.id, c.role])), rows = live().filter(s => !excused(s));
  // details() is keyed by the role being ranked, which is the other one from the scorers
  const out = { leader: details(rows.filter(s => roleOf[s.scorer_id] === 'follower'), 'follower'), follower: details(rows.filter(s => roleOf[s.scorer_id] === 'leader'), 'leader') };
  // names go out only for dancers the projector shows by name: the top three and the category leaders
  for (const role of ['leader', 'follower']) {
    const shown = new Set(standings(rankings(), role).filter(r => r.place <= 3 || out[role][r.number]?.near).map(r => r.number));
    for (const [axis] of AXES) {
      const order = Object.entries(out[role]).sort((a, b) => b[1].axes[axis].score - a[1].axes[axis].score);
      order.slice(0, order[0]?.[1].axes[axis].solo ? 1 : 3).forEach(([n]) => shown.add(Number(n)));
    }
    for (const c of S.competitors) if (c.role === role && shown.has(c.number) && out[role][c.number] && c.name) out[role][c.number].name = c.name;
  }
  return out;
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

// A bye is kept with the pairings. Its scores stay on file but do not count.
const byes = round => (pairingsNow()[round] || {}).bye || [];
function excused(s) {
  const c = S.competitors.find(x => x.id === s.scorer_id);
  return !!c && byes(s.round).some(([l, f]) => (c.role === 'leader' ? l : f) === c.number);
}
const withByes = (couples, n = S.comp.current_round) => {
  const p = pairingsNow()[n];
  return { ...pairingsNow(), [n]: { ...p, bye: couples } };
};
const couple = ([l, f]) => tag('leader', l) + '+' + tag('follower', f);

// ---- the big button ----
const finish = () => patchComp({ phase: 'closed', round_open: false });
async function startRound(round) {
  await load(true); // pair from the current list, not the one on screen a few seconds ago
  const leaving = S.competitors.filter(c => c.active && isLeaving(c));
  const staying = S.competitors.map(c => (leaving.includes(c) ? { ...c, active: false } : c));
  if (!['leader', 'follower'].every(r => staying.some(c => c.active && c.role === r))) throw new Error('Need at least one leader and one follower.');
  const next = makePairings(round, staying, pairingsNow(), S.scores);
  // nobody dances with the same partner twice: when too few new couples are left, it is over
  if (next.pairs.length < enough(staying)) {
    if (round === S.comp.current_round) throw new Error('Too few couples could dance without repeating a partner, so these pairs stay as they are.');
    const last = round - 1;
    try { await requireAll(); }
    catch (e) { throw new Error(`Too few new partners are left, so round ${last} is the last. ${e.message} Then press Finish competition.`); }
    await finish();
    alert(`Fewer than half the couples could get a new partner. The competition has finished after ${last} round(s).`);
    return;
  }
  for (const c of leaving) await api('competitors?id=eq.' + c.id, 'PATCH', { active: false });
  await patchComp({ phase: 'live', current_round: round, dances: round, round_open: false,
    round_started_at: new Date().toISOString(), pairings: { ...pairingsNow(), [round]: next } });
}
const openScoring = () => patchComp({ round_open: true });
// Finishing needs every score. The next round may start with cards still to type in,
// but the round after that may not.
function requireEarlier() {
  const o = owed();
  if (o) throw new Error(`Enter round ${o.round} first: ${tags(o.missing)}.`);
}
async function requireAll() {
  await load(true);
  requireEarlier();
  const { missing } = progress();
  if (missing.length) throw new Error(`Still waiting for ${tags(missing)}.`);
}
async function nextRound() {
  await requireAll();
  await startRound(S.comp.current_round + 1);
}
async function nextRoundOwing() {
  await load(true);
  requireEarlier();
  const n = S.comp.current_round, { missing } = progress();
  if (missing.length && !confirm(`Close round ${n} without ${tags(missing)}?\n\nTheir phones can no longer send it: you type it in from paper cards. Round ${n + 2} cannot start until you have.`)) return;
  await startRound(n + 1);
}
async function finishNow() {
  await load(true);
  const n = S.comp.current_round, p = pairingsNow()[n];
  requireEarlier();
  if (state() === 'dancing') {
    if (confirm(`Finish now? Round ${n} has not been scored, so every couple gets a bye for it.`))
      await patchComp({ phase: 'closed', round_open: false, ...(p && { pairings: withByes(p.pairs) }) });
    return;
  }
  await requireAll();
  if (confirm(`Finish after ${S.comp.current_round} round(s)?` + (n < 9 ? ' (About 9 rounds gives reliable results.)' : ''))) await finish();
}
async function byeMissing(n) {
  await load(true);
  const p = pairingsNow()[n], ids = new Set(progress(n).missing.map(x => x.id));
  const couples = ((p && p.pairs) || []).filter(([l, f]) => ids.has(person('leader', l)?.id) || ids.has(person('follower', f)?.id));
  if (!couples.length) return;
  if (!confirm(`Give a bye for round ${n} to ${couples.map(couple).join(', ')}?\n\nNeither dancer's score for this round will count, even if one of them already sent it.`)) return;
  await patchComp({ round_open: S.comp.round_open, pairings: withByes([...byes(n), ...couples], n) });
}
const takeBackByes = () => patchComp({ round_open: S.comp.round_open, pairings: withByes([]) });

async function publish() {
  await load(true);
  const rows = rankings();
  if (!rows.length) throw new Error('There are no scores to publish.');
  if (!confirm('Publish the results? They appear on the projector and on every dancer’s phone.')) return;
  const batch = crypto.randomUUID ? crypto.randomUUID() : random();
  generation++;
  const records = rows.map(r => ({ competition_id: S.comp.id, role: r.role, number: r.number, score: r.score, scores_received: r.scores_received, batch_uuid: batch }));
  const extra = resultDetails();
  try { await api('rankings', 'POST', records.map(r => ({ ...r, details: extra[r.role][r.number] }))); }
  catch (e) {
    // a database without the details column still gets the rankings; only the extra screens are lost
    if (!/details/.test(e.detail || '')) throw e;
    await api('rankings', 'POST', records);
    alert('Published without category winners and error bars: run migrate_result_details.sql in Supabase, then publish again.');
  }
  await patchComp({ phase: 'published', published_at: new Date().toISOString(), round_open: false });
}

// ---- fix something ----
async function addDancer() {
  const { role, first, last } = S.add;
  if (!first.trim() || !last.trim()) throw new Error('Enter first and last name.');
  await load(true);
  const number = Math.max(0, ...S.competitors.filter(c => c.role === role).map(c => c.number)) + 1;
  const n = S.comp.current_round;
  if (n) {
    // a late dancer needs enough dances for a fair score
    const withThem = [...S.competitors.map(c => (isLeaving(c) ? { ...c, active: false } : c)), { id: -1, role, number, active: true }];
    const left = roundsLeft(n + 1, withThem, pairingsNow(), S.scores);
    if (left < 3) throw new Error(`Not added: only ${left} more round(s) would have new partners for at least half the couples, and a late dancer needs 3.`);
  }
  const token = random();
  await api('competitors', 'POST', { competition_id: S.comp.id, role, number, name: `${first.trim()} ${last.trim()}`, token_hash: await sha(token), registration: 'paper', checked_in: true });
  const joins = S.comp.current_round ? ` They dance from round ${S.comp.current_round + 1}.` : '';
  set({ add: { role, first: '', last: '' }, link: phoneLink(role, number, token),
    done: `Added ${cap(role)} ${number}. Hand them tag ${tag(role, number)}${number > 70 ? ' (handwritten: printed tags stop at 70)' : ''}.${joins} Phone: scan the code below. No phone: give them score cards.` });
}
function phoneLink(role, number, token) {
  const url = new URL('index.html', location.href) + `?c=${S.comp.id}&t=${token}`;
  const q = window.qrcode(0, 'M'); q.addData(url); q.make();
  return { who: tag(role, number), img: q.createDataURL(6, 8) };
}
// ---- score sheet ----
const FIELDS = ['partner', ...AXES.map(a => a[0])];
const cells = s => Object.fromEntries(FIELDS.map(k => [k, s ? String(k === 'partner' ? s.partner_number : s[k]) : '']));
function sheetRows(round) {
  const p = pairingsNow()[round] || {}, scores = new Map(live().filter(s => s.round === round).map(s => [s.scorer_id, s]));
  const rows = new Map();
  const add = (c, paired) => c && !rows.has(c.id) && rows.set(c.id, { c, paired, score: scores.get(c.id) });
  for (const [l, f] of p.pairs || []) { add(person('leader', l), f); add(person('follower', f), l); }
  for (const id of scores.keys()) add(S.competitors.find(c => c.id === id));
  return [...rows.values()].sort((a, b) => a.c.role.localeCompare(b.c.role) * -1 || a.c.number - b.c.number)
    .map(r => ({ ...r, key: round + ':' + r.c.id, original: { ...cells(r.score), partner: String(r.score ? r.score.partner_number : r.paired || '') } }));
}
function type(row, k, value) {
  const old = S.edits[row.key] || { ...row.original, base: row.score ? row.score.id : null };
  const next = { ...old, [k]: value }, edits = { ...S.edits, [row.key]: next };
  if (FIELDS.every(f => next[f] === row.original[f]) && next.base === (row.score ? row.score.id : null)) delete edits[row.key];
  set({ edits });
}
async function saveSheet() {
  await load(true);
  const todo = [], problems = [], odd = [];
  for (const [key, e] of Object.entries(S.edits)) {
    const [round, id] = key.split(':').map(Number);
    const c = S.competitors.find(x => x.id === id);
    if (!c) continue;
    const who = `${tag(c.role, c.number)} round ${round}`;
    const values = AXES.map(([k]) => e[k].trim().replace(',', '.'));
    if (values.every(v => v === '')) {
      todo.push({ key, who, body: { p_round: round, p_scorer: id, p_expected: e.base, p_partner: null, p_musicality: null, p_technique: null, p_teamwork: null }, remove: e.base !== null });
      continue;
    }
    const mate = person(other(c.role), +e.partner);
    if (!mate) problems.push(`${who}: there is no ${cap(other(c.role))} "${e.partner}"`);
    if (values.some(v => v === '' || !(+v >= LOW && +v <= HIGH))) problems.push(`${who}: all three scores must be ${LOW} to ${HIGH}`);
    const paired = sheetRows(round).find(r => r.c.id === id)?.paired;
    if (mate && paired && paired !== mate.number) odd.push(`${who}: with ${tag(mate.role, mate.number)}`);
    todo.push({ key, who, body: { p_round: round, p_scorer: id, p_expected: e.base, p_partner: +e.partner, p_musicality: +values[0], p_technique: +values[1], p_teamwork: +values[2] } });
  }
  if (problems.length) throw new Error('Nothing saved. ' + problems.join('; ') + '.');
  const removed = todo.filter(t => t.remove).length;
  if (odd.length && !confirm(`These differ from the pairing list:\n${odd.join('\n')}\n\nSave anyway?`)) return;
  if (removed && !confirm(`${removed} score(s) you cleared will be removed. Continue?`)) return;
  let count = 0;
  const failed = [];
  for (const t of todo) {
    try {
      if (t.body.p_musicality !== null || t.remove) { await api('rpc/operator_score', 'POST', { p_competition: S.comp.id, ...t.body }); count++; }
      const edits = { ...S.edits }; delete edits[t.key]; set({ edits });
    } catch (e) {
      if (e.status === 404) throw new Error('The database needs updating first: run migrate_score_changes.sql in Supabase.');
      if (!/changed meanwhile/.test(e.detail || '')) throw e;
      failed.push(t.who);
    }
  }
  generation++;
  if (failed.length) throw new Error(`Saved ${count}. Not saved, because the score changed while you were typing: ${failed.join(', ')}. Press ↺ on that row to see it.`);
  set({ done: `Saved ${count} change(s).` });
}
async function toggleLeft(c) {
  await load(true);
  const st = state(), n = S.comp.current_round;
  const now = S.competitors.find(x => x.id === c.id);
  const inRound = st === 'dancing' || st === 'scoring';
  if (inRound && now.active) {
    // applied when the next pairs are drawn
    const staying = leavingList(n).filter(([r, m]) => !(r === now.role && m === now.number));
    const leaving = isLeaving(now) ? staying : [...staying, [now.role, now.number]];
    if (!isLeaving(now) && !confirm(`Drop ${tag(now.role, now.number)} from round ${n + 1} on?`)) return;
    await patchComp({ round_open: S.comp.round_open, pairings: { ...pairingsNow(), [n]: { ...pairingsNow()[n], leaving } } });
    return;
  }
  if (now.active && !confirm(`${tag(now.role, now.number)} has left?`)) return;
  await api('competitors?id=eq.' + now.id, 'PATCH', { active: !now.active });
}
async function newPhone(c) {
  if (!confirm(`Make a new code for ${cap(c.role)} ${c.number}? Their old phone stops working.`)) return;
  const token = random();
  await api('competitors?id=eq.' + c.id, 'PATCH', { token_hash: await sha(token) });
  set({ link: phoneLink(c.role, c.number, token) });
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
    S.scores.map(s => [s.round, who[s.scorer_id]?.role, who[s.scorer_id]?.number, s.partner_number, s.musicality, s.technique, s.teamwork, s.voided || excused(s)].join(',')).join('\n'));
}
function exportRankings() {
  const rows = rankings();
  download(fileStem() + '_rankings.csv', 'role,place,number,score,scores_received\n' + ['leader', 'follower'].flatMap(role =>
    rows.filter(r => r.role === role).map((r, i) => [role, i + 1, r.number, r.score, r.scores_received].join(','))).join('\n'));
}

// ---- screens ----
const Field = ({ obj, k, label, mode }) => html`<label>${label}<input inputmode=${mode} value=${S[obj][k]} onInput=${e => set({ [obj]: { ...S[obj], [k]: e.target.value } })} /></label>`;
const Big = ({ label, run, off }) => html`<button class="big" disabled=${off || S.busy || !S.armed} onClick=${() => act(run)}>${S.busy ? 'Working…' : label}</button>`;
const Small = ({ label, run, off }) => html`<button class="wide" disabled=${off || S.busy} onClick=${() => act(run)}>${label}</button>`;

function Results() {
  const rows = rankings(), names = c => (person(c.role, c.number) || {}).name || '';
  return html`${warnings().length > 0 && html`<div class="warn">${warnings().map(w => html`<div>${w}</div>`)}</div>`}
    ${['leader', 'follower'].map(role => html`<h2>${cap(role)}s</h2><table><tr><th>Place</th><th>Dancer</th><th>Score</th></tr>
      ${rows.filter(r => r.role === role).map((r, i) => html`<tr><td>${i + 1}</td><td>${tag(r.role, r.number)} ${names(r)}</td><td><b>${r.score.toFixed(2)}</b></td></tr>`)}</table>`)}`;
}

async function savePdf() {
  await load(true);
  const rows = rankings();
  if (!rows.length) throw new Error('There are no scores yet.');
  printReport({ title: S.comp.name, rows, details: resultDetails(), name: (role, n) => (person(role, n) || {}).name || '' });
}

function Owed() {
  const o = owed();
  return o && html`<div class="warn"><b>Round ${o.round} cards to enter: ${tags(o.missing)}</b>
    <p class="small">Round ${S.comp.current_round + 1} cannot start until these are in.</p>
    <button class="wide" onClick=${() => set({ sheet: true, sheetRound: o.round, done: '', error: '' })}>Enter round ${o.round} cards</button>
    <button class="link" disabled=${S.busy} onClick=${() => act(() => byeMissing(o.round))}>Card lost? Give a bye instead</button></div>`;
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
      <${Owed} />
      <${Big} label="Open scoring" run=${openScoring} />
      <${Small} label="Finish competition" run=${finishNow} />
      ${p && html`<div class="chips">${p.pairs.map(([l, f]) => html`<span>${tag('leader', l)} + ${tag('follower', f)}</span>`)}</div>`}`;
  }
  if (st === 'scoring') {
    const { total, missing } = progress(), late = !!owed();
    const p = pairingsNow()[c.current_round], out = new Set(missing.map(x => x.id));
    const everyone = p ? p.pairs.flatMap(([l, f]) => [person('leader', l), person('follower', f)]).filter(x => x && x.active) : S.competitors.filter(x => x.active);
    return html`<p class="mut">Round ${c.current_round} · scoring open</p>
      <h1>${total - missing.length} of ${total} in</h1>
      <p>${missing.length ? 'Waiting for ' + missing.map(x => tag(x.role, x.number)).join(', ') : 'Everyone has scored.'}</p>
      ${byes(c.current_round).length > 0 && html`<p>Bye: ${byes(c.current_round).map(couple).join(', ')}
        <button class="link" disabled=${S.busy} onClick=${() => act(takeBackByes)}>Take back</button></p>`}
      ${c.current_round < MAX_ROUNDS && html`<${Big} label=${'Start round ' + (c.current_round + 1)} run=${nextRound} off=${missing.length > 0 || late} />`}
      <${Owed} />
      ${missing.length > 0 && !late && c.current_round < MAX_ROUNDS && html`<${Small} label=${`Start round ${c.current_round + 1}, type the missing cards while they dance`} run=${nextRoundOwing} />`}
      <${Small} label="Finish competition" run=${finishNow} off=${missing.length > 0 || late} />
      ${missing.length > 0 && html`<p class="mut small">Finishing needs every score.</p><${Small} label="Give a bye to the couples still missing" run=${() => byeMissing(c.current_round)} />`}
      <div class="chips">${everyone.map(x => html`<span class=${out.has(x.id) ? 'waiting' : 'in'}>${tag(x.role, x.number)}${out.has(x.id) ? '' : ' ✓'}</span>`)}</div>`;
  }
  if (st === 'closed') return html`<p class="mut">Finished after ${c.current_round} round(s)</p><h1>Check, then publish</h1>
    <${Big} label="Publish results" run=${publish} />
    <${Small} label="Full results, all dancers (PDF)" run=${savePdf} />
    <${Small} label="Reopen scoring for the last round" run=${() => patchComp({ phase: 'live', round_open: true })} />
    <${Results} />`;
  return html`<p class="mut">${st === 'published' ? 'Results are on the projector' : 'Archived'}</p><h1>Done</h1>
    <button class="big" onClick=${exportScores}>Save scores (CSV)</button>
    <button class="wide" onClick=${exportRankings}>Save results (CSV)</button>
    <${Small} label="Full results, all dancers (PDF)" run=${savePdf} />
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
    ${S.link && html`<div class="card center"><p>Scan with ${S.link.who}'s phone. Shown once.</p><img alt="QR code" src=${S.link.img} style="max-width:100%" />
      <button class="wide" onClick=${() => set({ link: null })}>Done</button></div>`}
    ${open && html`<details><summary>${st === 'registering' ? 'Add a dancer' : 'Add a late dancer'}</summary>
      <div class="two">${['leader', 'follower'].map(r => html`<button class=${r + (S.add.role === r ? ' on' : '')} onClick=${() => set({ add: { ...S.add, role: r } })}>${cap(r)}</button>`)}</div>
      <form onSubmit=${e => { e.preventDefault(); act(addDancer); }}><${Field} obj="add" k="first" label="First name" /><${Field} obj="add" k="last" label="Last name" />
      <button class="wide" type="submit" disabled=${S.busy}>Add</button></form></details>`}
    ${editable && S.comp.current_round > 0 && html`<button class="wide" onClick=${() => set({ sheet: true, sheetRound: S.comp.current_round, done: '', error: '' })}>
      Score sheet: paper cards and corrections</button>`}
    ${editable && who && html`<details><summary>Drop a dancer, or change their phone</summary>
      <select value=${who.id} onChange=${e => set({ who: e.target.value, link: null })}>
        ${S.competitors.map(c => html`<option value=${c.id}>${tag(c.role, c.number)} ${c.name || ''}${!c.active ? ' (left)' : open && isLeaving(c) ? ' (leaving)' : ''}</option>`)}</select>
      <${Small} label=${!who.active ? 'They are back' : open && isLeaving(who) ? 'Keep them in after all' : 'Drop this dancer'} run=${() => toggleLeft(who)} />
      <${Small} label="New code for their phone" run=${() => newPhone(who)} /></details>`}
    ${st === 'dancing' && html`<details><summary>Shuffle this round's pairs again</summary>
      <p class="mut small">Also takes out anyone you just dropped, and adds late arrivals.</p><${Small} label="Shuffle again" run=${() => startRound(S.comp.current_round)} /></details>`}`;
}

function Sheet() {
  const round = Math.min(S.sheetRound || S.comp.current_round, S.comp.current_round);
  const rows = sheetRows(round), pending = Object.keys(S.edits).length;
  // Enter goes down the column, as in a spreadsheet
  const down = (e, k, i) => { if (e.key === 'Enter') { e.preventDefault(); document.querySelector(`[data-cell="${k}-${i + 1}"]`)?.focus(); } };
  return html`<section class="sheet">
    <div class="tabs"><span>Round</span>${Array.from({ length: S.comp.current_round }, (_, i) => html`
      <button class=${i + 1 === round ? 'on' : ''} onClick=${() => set({ sheetRound: i + 1 })}>${i + 1}</button>`)}</div>
    <p class="mut small">Type paper cards into the empty rows, or overwrite a wrong score. Clear all three scores to remove one. Nothing changes until you press Save.</p>
    <table><tr><th>Dancer</th><th>Partner no.</th>${AXES.map(a => html`<th>${a[1]}</th>`)}<th></th></tr>
    ${rows.map((row, i) => {
      const e = S.edits[row.key], bye = byes(round).some(([l, f]) => (row.c.role === 'leader' ? l : f) === row.c.number);
      return html`<tr key=${row.key}><td><b>${tag(row.c.role, row.c.number)}</b> ${row.c.name || ''}</td>
        ${FIELDS.map(k => html`<td><input data-cell=${k + '-' + i} aria-label=${`${tag(row.c.role, row.c.number)} ${k}`} inputmode="decimal" disabled=${bye}
          class=${e && e[k] !== row.original[k] ? 'dirty' : ''} value=${(e || row.original)[k]} onInput=${ev => type(row, k, ev.target.value)} onKeyDown=${ev => down(ev, k, i)} /></td>`)}
        <td>${bye ? 'bye' : e && html`<button title="Discard my change" onClick=${() => { const edits = { ...S.edits }; delete edits[row.key]; set({ edits }); }}>↺</button>`}</td></tr>`;
    })}</table>
    <div class="bar"><button class="big" disabled=${S.busy || !pending} onClick=${() => act(saveSheet)}>${S.busy ? 'Saving…' : pending ? `Save ${pending} change(s)` : 'No changes'}</button>
    <button onClick=${() => set({ sheet: false })}>Back to the round</button></div>
  </section>`;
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
    <header>${S.comps.length > 0 && html`<select aria-label="Competition" value=${c.id} disabled=${S.busy} onChange=${e => { const id = +e.target.value; generation++; S.edits = {}; S.sheet = false; S.comp = S.comps.find(x => x.id === id); store.set('jj-operator-comp', id); act(async () => {}); }}>
      ${S.comps.map(x => html`<option value=${x.id}>${x.name}${x.archived ? ' (archived)' : ''}</option>`)}</select>`}
      ${c && html`<a href=${'display.html?c=' + c.id} target="_blank" rel="noopener">Open the projector screen ↗</a>`}</header>
    ${S.sheet && c && c.current_round > 0 ? html`<div class="wholerow">
      ${S.error && html`<div class="err" role="alert">${S.error}</div>`}${S.done && html`<div class="warn" role="status">${S.done}</div>`}<${Sheet} /></div>` : html`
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
    </aside>`}
  </main>`;
}

addEventListener('beforeunload', e => { if (Object.keys(S.edits).length) e.preventDefault(); });
set({});
setInterval(() => {
  if (!S.session || S.busy) return;
  load().catch(e => set(S.comps ? { stale: true } : { error: e.message }));
}, 4000);
if (S.session) load().catch(e => set({ error: e.message }));
registerWorker();
