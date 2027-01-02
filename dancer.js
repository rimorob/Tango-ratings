// Dancer phone: register once, then one screen per moment.
import { html, render, AXES, LOW, HIGH, MIDDLE, cap, other, tag, store, sha, random, net, headers, anonGet, published, standings, registerWorker } from './common.js';

const params = new URLSearchParams(location.search), cId = params.get('c') || '';
const COMP = `competitions?select=current_round,round_open,phase,pairings,published_at&id=eq.${cId}`;
const S = {
  view: 'loading',            // loading | noqr | missing | unregistered | register | app
  me: null, comp: null, roster: [], offline: false,
  scores: {}, partner: '', editPartner: false, formRound: null, doneRound: null,
  unsent: '', note: '', busy: false, revising: false, reg: { first: '', middle: '', last: '' }, hello: false,
  results: null, resultsAt: null,
};
const set = patch => { Object.assign(S, patch); render(html`<${App} />`, document.getElementById('root')); };

const isOut = c => c.phase === 'published' || (c.phase === 'archived' && !!c.published_at);
const doneKey = () => `jj-done-${cId}-${S.me.id}`;
const uuidKey = r => `jj-uuid-${cId}-${S.me.id}-${r}`;
const draftKey = () => `jj-draft-${cId}-${S.me.id}`;
const sentKey = () => `jj-sent-${cId}-${S.me.id}`;
const saved = key => { try { return JSON.parse(store.get(key)); } catch (e) { return null; } };

function myPair(comp) {
  const p = comp.pairings && comp.pairings[comp.current_round];
  if (!p || !Array.isArray(p.pairs)) return { known: false, bye: false, excused: false, partner: null };
  const mine = p.pairs.find(([l, f]) => (S.me.role === 'leader' ? l : f) === S.me.number);
  return {
    known: true,
    excused: (p.bye || []).some(([l, f]) => (S.me.role === 'leader' ? l : f) === S.me.number),
    bye: (p.sit || []).some(([r, n]) => r === S.me.role && n === S.me.number),
    partner: mine ? (S.me.role === 'leader' ? mine[1] : mine[0]) : null,
  };
}
const partnerNumber = () => {
  if (S.editPartner) return /^\d{1,2}$/.test(S.partner.trim()) && +S.partner > 0 ? +S.partner : null;
  return myPair(S.comp).partner;
};

// A new round clears the form. Anything filled in but never sent is kept on screen.
function applyCompetition(comp) {
  const round = comp.current_round;
  const patch = { comp };
  if (S.formRound !== round) {
    if (S.formRound > 0 && (S.doneRound !== S.formRound || S.revising) && Object.keys(S.scores).length) {
      patch.unsent = `${S.revising ? 'Your change to round ' + S.formRound : 'Round ' + S.formRound} was NOT sent. Show the operator: ${cap(other(S.me.role))} ${S.unsentPartner || '?'} · ` +
        AXES.map(([k, n]) => `${n} ${k in S.scores ? S.scores[k].toFixed(1) : '–'}`).join(' · ');
    }
    const draft = saved(draftKey());
    const restored = draft && draft.round === round;
    Object.assign(patch, {
      formRound: round, note: '', hello: false,
      scores: restored ? draft.scores : {},
      partner: restored ? draft.partner : '',
      editPartner: restored ? draft.editPartner : false,
      revising: !!(restored && draft.revising),
    });
    if (S.formRound !== null && comp.round_open && navigator.vibrate) navigator.vibrate([200, 100, 200]);
  } else if (comp.round_open && S.comp && !S.comp.round_open && navigator.vibrate) navigator.vibrate([200, 100, 200]);
  set(patch);
}
function edit(patch) {
  set(patch);
  S.unsentPartner = partnerNumber();
  store.set(draftKey(), JSON.stringify({ round: S.formRound, scores: S.scores, partner: S.partner, editPartner: S.editPartner, revising: S.revising }));
}

let polling = false;
async function poll() {
  if (polling || S.busy || !S.me) return;
  polling = true;
  try {
    const [rows, roster] = await Promise.all([
      anonGet(COMP),
      anonGet(`competitors?select=role,number,active&competition_id=eq.${cId}`),
    ]);
    S.roster = roster; S.offline = false;
    if (rows[0]) applyCompetition(rows[0]); else set({});
    await loadResults();
  } catch (e) { set({ offline: true }); }
  finally { polling = false; }
}

// Fetched once per publish, not on every poll.
async function loadResults() {
  const at = S.comp.published_at;
  if (!isOut(S.comp) || (S.results && S.resultsAt === at)) return;
  try {
    const results = await published(cId);
    if (!results.length) return;
    set({ results, resultsAt: at });
    if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
  } catch (e) {} // the next poll tries again
}

async function send() {
  if (S.busy) return;
  const round = S.formRound;
  set({ busy: true, note: '' });
  try {
    try {
      const rows = await anonGet(COMP);
      if (rows[0]) applyCompetition(rows[0]);
    } catch (e) {}
    if (S.comp.current_round !== round) return set({ note: 'The round changed before you sent. See the yellow note.' });
    if (!S.comp.round_open || S.comp.phase !== 'live') return set({ note: 'Scoring is closed. Show the operator your scores.' });
    const partner = partnerNumber(), opp = other(S.me.role), pair = myPair(S.comp);
    if (!partner) return;
    if (S.roster.length && !S.roster.some(x => x.role === opp && x.number === partner && x.active))
      return set({ note: `There is no ${cap(opp)} ${partner}. Check their number.` });
    if (pair.known && pair.partner !== partner && !confirm(`The pairing list does not show you with ${cap(opp)} ${partner}. Send it anyway?`)) return;
    // the same id for every retry of the same score, so a lost reply cannot count twice
    const sig = JSON.stringify([partner, AXES.map(([k]) => S.scores[k])]);
    let uuid = saved(uuidKey(round));
    if (!uuid || uuid.sig !== sig) { uuid = { sig, id: random() }; store.set(uuidKey(round), JSON.stringify(uuid)); }
    let status = 0, problem = '';
    for (let attempt = 0; attempt < 3; attempt++) {
      if (attempt) await new Promise(r => setTimeout(r, 1500));
      try {
        ({ status, problem } = await deliver(round, partner, uuid.id));
        if (status && status < 500) break;
      } catch (e) { status = 0; }
    }
    if (status === 200 || status === 201) {
      store.set(doneKey(), round); store.set(sentKey(), JSON.stringify({ round, partner, scores: S.scores }));
      store.del(draftKey()); store.del(uuidKey(round));
      return set({ doneRound: round, revising: false, unsent: '' });
    }
    set({ note: !status || status >= 500 ? 'No signal. Your scores are still here. Tap Send again.'
      : /closed/.test(problem) ? 'Scoring is closed. Show the operator your scores.'
      : /partner/.test(problem) ? `There is no ${cap(opp)} ${partner}. Check their number.`
      : /bye/.test(problem) ? 'The operator gave your couple a bye this round. No score needed.'
      : 'Not accepted. See the operator.' });
  } finally { set({ busy: false }); }
}

// Saves or replaces this dancer's score for the round.
async function deliver(round, partner, id) {
  const token = store.get('jj-token-' + cId);
  const r = await net('/rest/v1/rpc/dancer_score', { method: 'POST', headers: headers(), body: JSON.stringify({
    p_competition: +cId, p_round: round, p_token: token, p_partner: partner, p_musicality: S.scores.musicality,
    p_technique: S.scores.technique, p_teamwork: S.scores.teamwork, p_client_uuid: id }) });
  if (r.status !== 404) return { status: r.status, problem: r.ok ? '' : ((await r.json().catch(() => null)) || {}).message || '' };
  // database not updated yet: a first score can still be sent, a change cannot
  const old = await net('/rest/v1/scores_v2', { method: 'POST', headers: headers(null, { Prefer: 'return=minimal' }),
    body: JSON.stringify({ competition_id: +cId, round, scorer_id: S.me.id, partner_number: partner, client_uuid: id, ...S.scores }) });
  return { status: old.status === 409 && !S.revising ? 201 : old.status, problem: '' };
}
function change() {
  const last = saved(sentKey()), mine = last && last.round === S.formRound ? last : null;
  edit({ revising: true, note: '', scores: mine ? mine.scores : {}, partner: mine ? String(mine.partner) : '',
    editPartner: !!mine && mine.partner !== myPair(S.comp).partner });
}

// ---- who is this phone? ----
async function lookup(token, evenIfLeft) {
  const rows = await anonGet(`competitors?select=id,role,number&competition_id=eq.${cId}&token_hash=eq.${await sha(token)}${evenIfLeft ? '' : '&active=eq.true'}`);
  return rows[0] || null;
}
function enter(me, token, hello) {
  store.set('jj-token-' + cId, token); store.del('jj-pending-' + cId); store.set('jj-last', cId);
  S.me = me;
  S.doneRound = +store.get(doneKey()) || null;
  set({ view: 'app', offline: false, hello: !!hello });
  if (hello) S.formRound = S.comp.current_round;
  applyCompetition(S.comp);
  loadResults();
  net('/rest/v1/competitors?id=eq.' + me.id, { method: 'PATCH', headers: headers(), body: JSON.stringify({ checked_in: true }) }).catch(() => {});
  setInterval(poll, 4000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
}
async function register(role) {
  if (S.busy) return;
  const first = S.reg.first.trim(), last = S.reg.last.trim(), middle = S.reg.middle.replace(/[^\p{L}]/gu, '').toUpperCase();
  if (!first || !last) return set({ note: 'Enter your first and last name, then tap your role.' });
  set({ busy: true, note: 'Registering…' });
  try {
    // saved before sending: if the reply is lost we find that registration instead of making a second one
    const token = store.get('jj-pending-' + cId) || random();
    store.set('jj-pending-' + cId, token);
    let me = await lookup(token);
    if (!me) {
      const r = await net('/rest/v1/rpc/register_dancer', {
        method: 'POST', headers: headers(),
        body: JSON.stringify({ p_competition: +cId, p_role: role, p_name: first + (middle ? ' ' + middle + '.' : '') + ' ' + last, p_token_hash: await sha(token) }),
      });
      if (!r.ok) {
        const m = ((await r.json().catch(() => null)) || {}).message || '';
        return set({ note: /closed/.test(m) ? 'Registration is closed. See the operator.' : /full/.test(m) ? 'Registration is full for this role. See the operator.' : 'Could not register. Try again, or see the operator.' });
      }
      me = await lookup(token);
    }
    if (!me) throw new Error('not found');
    set({ note: '' });
    enter(me, token, true);
  } catch (e) { set({ note: 'No signal. Tap your role again.' }); }
  finally { set({ busy: false }); }
}

async function boot() {
  if (!/^\d+$/.test(cId)) {
    const last = store.get('jj-last');
    if (last) return location.replace(location.pathname + '?c=' + last);
    return set({ view: 'noqr' });
  }
  try {
    const rows = await anonGet(COMP);
    if (!rows[0]) return set({ view: 'missing', offline: false });
    S.comp = rows[0];
    S.roster = await anonGet(`competitors?select=role,number,active&competition_id=eq.${cId}`);
    for (const token of [params.get('t'), store.get('jj-token-' + cId), store.get('jj-pending-' + cId)]) {
      if (!token) continue;
      // someone marked as gone can still see the results
      const me = await lookup(token, isOut(S.comp));
      if (me) return enter(me, token);
    }
    set({ view: params.get('register') === '1' ? 'register' : 'unregistered', offline: false });
  } catch (e) { set({ offline: true }); setTimeout(boot, 3000); }
}

// ---- screens ----
function ScoreLine({ axis: [key, name, help] }) {
  const v = S.scores[key];
  const put = x => edit({ scores: { ...S.scores, [key]: Math.round(Math.max(LOW, Math.min(HIGH, x)) * 10) / 10 } });
  const where = v === undefined ? 0 : (v - LOW) / (HIGH - LOW) * 100;
  const at = e => { const b = e.currentTarget.getBoundingClientRect(); put(LOW + (e.clientX - b.left) / b.width * (HIGH - LOW)); };
  let start = null, dragging = false;
  // a vertical swipe scrolls the page and must not change a score
  const down = e => { start = [e.clientX, e.clientY]; dragging = false; e.currentTarget.dataset.x = e.clientX; e.currentTarget.dataset.y = e.clientY; };
  const move = e => {
    const el = e.currentTarget;
    if (el.dataset.x === undefined) return;
    const dx = e.clientX - el.dataset.x, dy = e.clientY - el.dataset.y;
    if (!el.dataset.drag && Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(dy)) { el.dataset.drag = '1'; el.setPointerCapture(e.pointerId); }
    if (el.dataset.drag) at(e);
  };
  const up = e => {
    const el = e.currentTarget;
    if (el.dataset.x !== undefined && (el.dataset.drag || Math.abs(e.clientY - el.dataset.y) < 10)) at(e);
    delete el.dataset.x; delete el.dataset.y; delete el.dataset.drag;
  };
  const cancel = e => { const el = e.currentTarget; delete el.dataset.x; delete el.dataset.y; delete el.dataset.drag; };
  const keys = e => {
    const step = { ArrowLeft: -0.1, ArrowRight: 0.1, ArrowDown: -1, ArrowUp: 1 }[e.key];
    if (step) { e.preventDefault(); put((v === undefined ? MIDDLE : v) + step); }
  };
  return html`<div class="axis">
    <div class="head"><div><div class="name">${name}</div><div class="mut small">${help}</div></div>
      <div class=${'val' + (v === undefined ? ' unset' : '')}>${v === undefined ? 'tap the line' : v.toFixed(1)}</div></div>
    <div class="line">
      <button aria-label=${name + ' down 0.1'} onClick=${() => put((v === undefined ? MIDDLE : v) - 0.1)}>−</button>
      <div class="track" data-axis=${key} role="slider" tabindex="0" aria-label=${name} aria-valuemin=${LOW} aria-valuemax=${HIGH} aria-valuenow=${v}
        onPointerDown=${down} onPointerMove=${move} onPointerUp=${up} onPointerCancel=${cancel} onKeyDown=${keys}>
        ${[0, 25, 50, 75, 100].map(p => html`<i class="tick" style=${`left:${p}%`}></i>`)}
        ${v !== undefined && html`<i class="fill" style=${`width:${where}%`}></i><i class="knob" style=${`left:${where}%`}></i>`}
      </div>
      <button aria-label=${name + ' up 0.1'} onClick=${() => put((v === undefined ? MIDDLE : v) + 0.1)}>+</button>
    </div>
    <div class="anchors"><span>1 beginner</span><span>average milonga dancer</span><span>10 pro</span></div>
  </div>`;
}

function ScoreForm() {
  const opp = other(S.me.role), pair = myPair(S.comp), partner = partnerNumber();
  const typing = S.editPartner || !pair.partner;
  if (!pair.partner && !S.editPartner) S.editPartner = true;
  const missing = AXES.filter(([k]) => !(k in S.scores)).map(([, n]) => n);
  return html`
    <h1>Score ${cap(opp)} ${partner || '…'}</h1>
    ${typing
      ? html`<label>${cap(opp)} number<input inputmode="numeric" maxlength="2" value=${S.partner} placeholder="number" onInput=${e => edit({ partner: e.target.value })} /></label>`
      : html`<button class="link" onClick=${() => edit({ editPartner: true })}>Not who you danced with?</button>`}
    ${AXES.map(a => html`<${ScoreLine} key=${a[0]} axis=${a} />`)}
    <button class="big" disabled=${S.busy || !partner || missing.length > 0} onClick=${send}>${S.busy ? 'Sending…' : S.revising ? 'Send the change' : 'Send'}</button>
    ${S.revising && html`<button class="link" onClick=${() => { store.del(draftKey()); set({ revising: false, scores: {}, note: '' }); }}>Keep the score I already sent</button>`}
    ${(missing.length > 0 || !partner) && html`<p class="center mut small">Still needed: ${[!partner && `${cap(opp)} number`, ...missing].filter(Boolean).join(', ')}</p>`}`;
}

function Results() {
  const mine = S.me.role, me = standings(S.results, mine).find(r => r.number === S.me.number);
  const count = S.results.filter(r => r.role === mine).length;
  return html`
    <div class="center"><h1>Results</h1>
      ${me ? html`<p class="you">You placed <b>${me.place}</b> of ${count} ${mine}s · ${me.score}</p>`
        : html`<p>You are not ranked: no scores were recorded for you.</p>`}</div>
    ${[mine, other(mine)].map(role => html`<h2>${cap(role)}s</h2><table class="results">
      ${standings(S.results, role).map(r => html`<tr class=${role === mine && r.number === S.me.number ? 'me' : ''}>
        <td>${r.place}</td><td>${cap(role)} ${r.number}${role === mine && r.number === S.me.number ? ' (you)' : ''}</td><td>${r.score}</td></tr>`)}
    </table>`)}`;
}

function Now() {
  const c = S.comp, round = c.current_round, pair = myPair(c), opp = other(S.me.role);
  if (isOut(c) && S.results) return html`<${Results} />`;
  if (['closed', 'published', 'archived'].includes(c.phase))
    return html`<div class="center"><h1>Thank you for dancing!</h1><p>Scoring is closed. Results will appear here.</p></div>`;
  if (round === 0)
    return html`<div class="center"><h1>You're in</h1><p>Grab name tag <b>${tag(S.me.role, S.me.number)}</b>${S.me.number > 70 ? ' (ask the operator: printed tags stop at 70)' : ''}.</p><p class="mut">Keep this page open. Your first partner appears here.</p></div>`;
  if (S.roster.some(x => x.role === S.me.role && x.number === S.me.number && !x.active))
    return html`<div class="center"><h1>You're marked as gone</h1><p>See the operator to rejoin.</p></div>`;
  if (pair.known && !pair.partner && !pair.bye)
    return html`<div class="center"><h1>You're in from the next round</h1><p>Keep this page open.</p></div>`;
  if (pair.bye)
    return html`<div class="center"><h1>Sit this one out</h1><p>Round ${round}. Enjoy the song.</p></div>`;
  if (pair.excused)
    return html`<div class="center"><h1>No score needed</h1><p>The operator gave your couple a bye for round ${round}.</p></div>`;
  if (S.doneRound === round && !(S.revising && c.round_open)) {
    const last = saved(sentKey());
    return html`<div class="center"><div class="huge" style="color:#137333">✓</div><h1>Sent</h1>
      ${last && last.round === round ? html`<p>${cap(opp)} ${last.partner} · ${AXES.map(([k, n]) => `${n} ${last.scores[k].toFixed(1)}`).join(' · ')}</p>` : html`<p>Your score for round ${round} is in.</p>`}
      ${c.round_open && html`<button class="wide" onClick=${change}>Change my score</button><p class="mut small">You can change it until scoring closes.</p>`}</div>`;
  }
  if (c.round_open) return html`<${ScoreForm} />`;
  return html`<div class="center"><p class="mut">Round ${round}${pair.partner ? ' · dance with' : ''}</p>
    ${pair.partner ? html`<div class="huge">${tag(opp, pair.partner)}</div>` : html`<h1>Find your partner on the projector</h1>`}
    <p class="mut">Put your phone away. Score when the song ends.</p></div>`;
}

function App() {
  const offline = S.offline && html`<div class="err">No signal. Retrying… keep this page open.</div>`;
  if (S.view === 'loading') return html`<main>${offline || html`<p class="center">Connecting…</p>`}</main>`;
  if (S.view === 'noqr') return html`<main><h1>Scan the QR code</h1><p>It's on the projector.</p><p class="small"><a class="mut" href="admin.html">Operator</a></p></main>`;
  if (S.view === 'missing') return html`<main><h1>Not found</h1><p>Scan the QR code on the projector again.</p></main>`;
  if (S.view === 'unregistered') return html`<main><h1>This phone isn't registered</h1><p>Scan the registration QR code, or see the operator.</p></main>`;
  if (S.view === 'register') {
    const field = (k, label, auto, max) => html`<label>${label}<input value=${S.reg[k]} autocomplete=${auto} maxlength=${max}
      onInput=${e => set({ reg: { ...S.reg, [k]: e.target.value } })} /></label>`;
    return html`<main>${offline}<h1>Join the Jack & Jill</h1>
      ${field('first', 'First name', 'given-name', 40)}${field('middle', 'Middle initial (optional)', 'additional-name', 1)}${field('last', 'Last name', 'family-name', 40)}
      <p class="center">Then tap one:</p>
      <div class="two"><button class="leader" disabled=${S.busy} onClick=${() => register('leader')}>I lead</button>
      <button class="follower" disabled=${S.busy} onClick=${() => register('follower')}>I follow</button></div>
      <p class="center">${S.note}</p></main>`;
  }
  return html`<main>
    <div class="center"><span class=${'badge ' + S.me.role}>${tag(S.me.role, S.me.number)}</span><div class="small mut">You are ${cap(S.me.role)} ${S.me.number}</div></div>
    ${offline}
    ${S.unsent && html`<div class="warn">${S.unsent}<br /><button class="link" onClick=${() => set({ unsent: '' })}>Done, hide this</button></div>`}
    ${S.note && html`<div class="err">${S.note}</div>`}
    <${Now} />
  </main>`;
}

set({});
boot();
registerWorker();
