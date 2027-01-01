// Shared by the dancer, operator and projector pages.
export { html, render } from './vendor/preact-htm.js';

export const SUPABASE = 'https://lugzltdwctjppgmrlrkr.supabase.co';
export const KEY = 'sb_publishable_-V96f3Ju_-YN0LprSvfrfQ_UthlFntk'; // public by design
export const AXES = [
  ['musicality', 'Musicality', 'Timing, phrasing, pauses'],
  ['technique', 'Technique', 'Balance, walk, embrace, clarity'],
  ['teamwork', 'Teamwork', 'Listening, comfort, recovery'],
];
// Scores run from 1 to 10, to one decimal. Middle of the line is average.
export const LOW = 1, HIGH = 10, MIDDLE = 5.5;
export const MAX_ROUNDS = 30; // ceiling of the database's check constraint

export const cap = r => (r === 'leader' ? 'Leader' : 'Follower');
export const other = r => (r === 'leader' ? 'follower' : 'leader');
export const tag = (role, n) => (role === 'leader' ? 'L' : 'F') + n;

export const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
  del(k) { try { localStorage.removeItem(k); } catch (e) {} },
};

const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
export const sha = async t => hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)));
export const random = () => hex(crypto.getRandomValues(new Uint8Array(16)));

// Every request gives up after `ms`: venue wifi hangs rather than fails.
export async function net(url, opts = {}, ms = 8000) {
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), ms);
  try { return await fetch(SUPABASE + url, { ...opts, signal: ctl.signal }); }
  finally { clearTimeout(timer); }
}
export const headers = (token, extra) =>
  ({ apikey: KEY, Authorization: 'Bearer ' + (token || KEY), 'Content-Type': 'application/json', ...extra });
export async function anonGet(path) {
  const r = await net('/rest/v1/' + path, { headers: headers() });
  if (!r.ok) throw new Error('server ' + r.status);
  return r.json();
}

export function registerWorker() {
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
}
