import numpy as np, json
from sim import arrays_for_role, eval_est, est_als
from sim_interaction import est_interaction_als
from sim_glinternet import est_glinternet_gamma

def gen_sparse(rng, rounds=6):
    def make(n):
        g=rng.normal(0,1,n); spec=rng.normal(0,1,(n,3))
        s=0.75*g[:,None]+0.66*spec
        return s, s.mean(axis=1)
    Ls,Lo=make(20); Fs,Fo=make(20)
    sev_L=rng.laplace(0,1.0,20); sev_F=rng.laplace(0,1.0,20)
    def sparse_gamma():
        g=np.ones(20); idx=rng.choice(20,3,replace=False); g[idx]=rng.choice([0.4,1.7],3)
        return g
    gam_L=sparse_gamma(); gam_F=sparse_gamma()
    pairings=np.array([rng.permutation(20) for _ in range(rounds)])
    edges=[]
    for r in range(rounds):
        for li in range(20):
            fi=int(pairings[r,li]); chem=rng.normal(0,0.7)
            a=5.5+0.8*gam_L[li]*Fs[fi]+0.4*Lo[li]+chem+sev_L[li]+rng.normal(0,0.5,3)
            b=5.5+0.8*gam_F[fi]*Ls[li]+0.4*Fo[fi]+chem+sev_F[fi]+rng.normal(0,0.5,3)
            edges.append(('L',li,'F',fi,np.clip(a,0,10).mean(),np.clip(a,0,10)))
            edges.append(('F',fi,'L',li,np.clip(b,0,10).mean(),np.clip(b,0,10)))
    return dict(Lo=Lo,Fo=Fo,edges=edges,gam_L=gam_L,gam_F=gam_F)

rng=np.random.default_rng(21)
agg={'additive':[],'free':[],'lasso':[]}
grm={'free':[],'lasso':[]}
nnz=[]
for rep in range(100):
    d=gen_sparse(rng)
    for M,truth,gt in ((arrays_for_role(d['edges'],'L',20,20),d['Lo'],d['gam_F']),(arrays_for_role(d['edges'],'F',20,20),d['Fo'],d['gam_L'])):
        a,_=est_als(M); agg['additive'].append(eval_est(truth,a))
        af,_,gf=est_interaction_als(M,lam_g=5); agg['free'].append(eval_est(truth,af)); grm['free'].append(float(np.sqrt(np.mean((gf-gt)**2))))
        al,gl,k,lam,_=est_glinternet_gamma(M); agg['lasso'].append(eval_est(truth,al)); grm['lasso'].append(float(np.sqrt(np.mean((gl-gt)**2)))); nnz.append(k)
out={k:dict(spearman=float(np.mean([x['spearman'] for x in v])),rmse_z=float(np.mean([x['rmse_z'] for x in v])),top5=float(np.mean([x['top5'] for x in v]))) for k,v in agg.items()}
out['gamma_rmse']={k:float(np.mean(v)) for k,v in grm.items()}
out['lasso_nnz_mean']=float(np.mean(nnz))
print(json.dumps(out,indent=2))
with open('results_sparse.json','w') as f: json.dump(out,f,indent=2)
