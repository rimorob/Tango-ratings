// ---- estimator: line-for-line port of estimator.R (keep the two in step) ----
// Nothing is hand-tuned: both shrinkage strengths come from this event's scores.
const meanOf=a=>a.reduce((s,v)=>s+v,0)/a.length;
const medianOf=a=>{const s=[...a].sort((x,y)=>x-y),h=s.length>>1;return s.length%2?s[h]:(s[h-1]+s[h])/2;};
function invert(A){const n=A.length,M=A.map((r,i)=>{const row=new Float64Array(2*n);row.set(r);row[n+i]=1;return row;});
 for(let c=0;c<n;c++){let p=c;for(let r=c+1;r<n;r++)if(Math.abs(M[r][c])>Math.abs(M[p][c]))p=r;
  [M[c],M[p]]=[M[p],M[c]];const d=M[c][c];for(let k=c;k<2*n;k++)M[c][k]/=d;
  for(let r=0;r<n;r++){const f=M[r][c];if(r===c||!f)continue;for(let k=c;k<2*n;k++)M[r][k]-=f*M[c][k];}}
 return M.map(r=>r.subarray(n));}
// EM variance components. obs: [{r: rater index, t: dancer index, y}]
function varianceComponents(obs,nR,nT){const N=obs.length,n=nT+nR,floor=v=>Math.max(v,1e-8);
 let mu=meanOf(obs.map(o=>o.y)),tauT=0.45,tauS=1.0,sig=0.57;
 for(let it=0;it<60;it++){const P=Array.from({length:n},()=>new Float64Array(n)),rhs=new Float64Array(n);
  for(const o of obs){const a=o.t,b=nT+o.r,w=1/sig;P[a][a]+=w;P[b][b]+=w;P[a][b]+=w;P[b][a]+=w;
   rhs[a]+=(o.y-mu)*w;rhs[b]+=(o.y-mu)*w;}
  for(let k=0;k<n;k++)P[k][k]+=1/(k<nT?tauT:tauS);
  const S=invert(P),u=S.map(row=>row.reduce((s,v,k)=>s+v*rhs[k],0));
  const resid=obs.map(o=>o.y-mu-u[o.t]-u[nT+o.r]);mu+=meanOf(resid);
  let sT=0,sS=0;for(let k=0;k<n;k++){const v=u[k]*u[k]+S[k][k];if(k<nT)sT+=v;else sS+=v;}
  tauT=floor(sT/nT);tauS=floor(sS/nR);
  let tr=0;for(const o of obs){const a=o.t,b=nT+o.r;tr+=S[a][a]+S[b][b]+2*S[a][b];}
  sig=floor((resid.reduce((s,v)=>s+v*v,0)+tr)/N);}
 return {lamSkill:sig/tauT,lamBias:sig/tauS};}
// Huber-weighted alternating sweeps for skill and rater bias.
function huberFit(obs,nR,nT,lamT,lamS){const c=1.345,damp=0.5,base=meanOf(obs.map(o=>o.y));
 let skill=new Array(nT).fill(0),bias=new Array(nR).fill(0);
 const sweep=(W,times)=>{for(let it=0;it<times;it++){
   const nt=new Array(nT).fill(0),dt=new Array(nT).fill(lamT),ns=new Array(nR).fill(0),ds=new Array(nR).fill(lamS);
   obs.forEach((o,i)=>{nt[o.t]+=W[i]*(o.y-base-bias[o.r]);dt[o.t]+=W[i];});
   for(let t=0;t<nT;t++)nt[t]/=dt[t];
   obs.forEach((o,i)=>{ns[o.r]+=W[i]*(o.y-base-nt[o.t]);ds[o.r]+=W[i];});
   for(let r=0;r<nR;r++)ns[r]/=ds[r];
   const center=meanOf(ns);
   skill=skill.map((v,t)=>damp*nt[t]+(1-damp)*v);bias=bias.map((v,r)=>damp*(ns[r]-center)+(1-damp)*v);}};
 sweep(obs.map(()=>1),50);
 for(let k=0;k<8;k++){const resid=obs.map(o=>o.y-base-bias[o.r]-skill[o.t]);
  const med=medianOf(resid),s=1.4826*medianOf(resid.map(v=>Math.abs(v-med)))+1e-9;
  sweep(resid.map(v=>Math.min(1,c*s/Math.max(Math.abs(v),1e-9))),30);}
 return {skill,bias,mu:base};}
// One pool. Only dancers who received a score are ranked.
export function estimate(rows,scorerRole){const oppRole=scorerRole==='leader'?'follower':'leader',cell={};
 for(const r of rows){const k=r.scorer_id+'|'+r.partner_number;
  (cell[k]=cell[k]||[]).push((+r.musicality+ +r.technique+ +r.teamwork)/3);}
 const cells=Object.entries(cell).map(([k,v])=>{const [s,d]=k.split('|');return {s:+s,d:+d,y:meanOf(v)};});
 if(!cells.length)return [];
 const raters=[...new Set(cells.map(o=>o.s))].sort((a,b)=>a-b),dancers=[...new Set(cells.map(o=>o.d))].sort((a,b)=>a-b);
 const obs=cells.map(o=>({r:raters.indexOf(o.s),t:dancers.indexOf(o.d),y:o.y}));
 const lam=varianceComponents(obs,raters.length,dancers.length);
 const fit=huberFit(obs,raters.length,dancers.length,lam.lamSkill,lam.lamBias);
 return dancers.map((d,t)=>{const got=obs.filter(o=>o.t===t).map(o=>o.y);
  return {role:oppRole,number:d,score:+(fit.mu+fit.skill[t]).toFixed(3),raw_mean:+meanOf(got).toFixed(3),
   scores_received:got.length};}).sort((a,b)=>b.score-a.score);}
