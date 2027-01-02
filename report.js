// The full results on paper: every dancer by name, with the plot. Printed, or saved as PDF,
// from the operator screen. The projector and phones keep their own, shorter, naming rules.
import { html, render, AXES, cap, tag, standings } from './common.js';

const W = 1000, H = 330, L = 34, B = 44;

function Plot({ role, list, lo, hi }) {
  const x = i => L + (i + 0.5) * (W - L) / list.length;
  const y = v => 8 + (hi - Math.min(hi, Math.max(lo, v))) * (H - B - 8) / Math.max(hi - lo, 1);
  const size = Math.max(4, Math.min(12, (W - L) / list.length * 0.9));
  return html`<svg viewBox=${`0 0 ${W} ${H}`} class="plot">
    ${Array.from({ length: hi - lo + 1 }, (_, k) => lo + k).map(v => html`<g><line x1=${L} x2=${W} y1=${y(v)} y2=${y(v)} stroke="#ddd" />
      <text x=${L - 6} y=${y(v) + 4} text-anchor="end" font-size="12">${v}</text></g>`)}
    ${list.map((r, i) => html`<g stroke="#1b2a6b" stroke-width="1.2" fill="none">
      <path d=${`M${x(i)} ${y(r.value + r.half)}V${y(r.value - r.half)}M${x(i) - 3} ${y(r.value + r.half)}h6M${x(i) - 3} ${y(r.value - r.half)}h6`} />
      <circle cx=${x(i)} cy=${y(r.value)} r="3" fill="#1b2a6b" />
      <text transform=${`translate(${x(i) + size / 3} ${H - B + 8}) rotate(-90)`} text-anchor="end" font-size=${size} fill="#000" stroke="none">${tag(role, r.number)}</text></g>`)}
  </svg>`;
}

function Role({ role, rows, details, name, lo, hi }) {
  const list = standings(rows, role).map(s => ({ ...s, value: Number(s.score),
    half: 1.96 * (details[role][s.number]?.se || 0), d: details[role][s.number] }));
  // the dancers the projector lists under each category: a clear leader, or else the nearest three
  const honors = {};
  for (const [axis, label] of AXES) {
    const order = list.filter(r => r.d).sort((a, b) => b.d.axes[axis].score - a.d.axes[axis].score);
    order.slice(0, order[0]?.d.axes[axis].solo ? 1 : 3).forEach(r => (honors[r.number] ||= []).push(label));
  }
  const result = r => [r.place <= 3 ? 'Top 3' : r.d?.near ? 'Runner up' : '', ...(honors[r.number] || [])].filter(Boolean).join(', ');
  return html`<section><h2>${cap(role)}s</h2>
    <${Plot} role=${role} list=${list} lo=${lo} hi=${hi} />
    <table><thead><tr><th>Place</th><th>No.</th><th>Name</th><th>Overall</th><th>95% range</th>${AXES.map(a => html`<th>${a[1]}</th>`)}<th>Honors</th></tr></thead>
    <tbody>${list.map(r => html`<tr><td>${r.place}</td><td>${tag(role, r.number)}</td><td>${name(role, r.number)}</td><td><b>${r.score}</b></td>
      <td>${r.half ? `${(r.value - r.half).toFixed(2)} to ${(r.value + r.half).toFixed(2)}` : ''}</td>
      ${AXES.map(a => html`<td>${r.d ? r.d.axes[a[0]].score.toFixed(2) : ''}</td>`)}<td>${result(r)}</td></tr>`)}</tbody></table></section>`;
}

export function printReport({ title, rows, details, name }) {
  const ends = rows.flatMap(r => {
    const half = 1.96 * (details[r.role][r.number]?.se || 0);
    return [Number(r.score) - half, Number(r.score) + half];
  });
  // both roles share one scale, so the two plots can be compared
  const lo = Math.max(1, Math.floor(Math.min(...ends))), hi = Math.min(10, Math.ceil(Math.max(...ends)));
  const box = document.getElementById('print');
  render(html`<h1>${title}: full results</h1><p>Bars show the 95% range. Where bars overlap, the order is not certain.</p>
    ${['leader', 'follower'].map(role => html`<${Role} role=${role} rows=${rows} details=${details} name=${name} lo=${lo} hi=${hi} />`)}`, box);
  window.print();
}
