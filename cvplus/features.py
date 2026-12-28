"""Opt-in app features. Nothing in this module modifies EqualRank."""
import json, re, hashlib
from pathlib import Path
from collections import Counter
from functools import lru_cache
from itertools import zip_longest
from math import log
import numpy as np
from cv_mood import tags
from threadpoolctl import threadpool_limits
from .plans import CAT

def hybrid(ids,left,right,alternating):
    # One minimax compromise, then two distinct picks from take turns.
    winner=int(np.lexsort((ids,left+right,np.maximum(left,right)))[0])
    out=[int(ids[winner])]
    for m in alternating:
        if m not in out:out.append(int(m))
        if len(out)>=3:break
    return out

def compromise(s,inputs,ranked):
    a,b=inputs["likes"],inputs["partner"]
    avoid=set(a+b+inputs.get('seen',[])+inputs.get('partner_seen',[]))
    pool=np.flatnonzero(~np.isin(s.duo.ids,list(avoid)))
    ids=s.duo.ids[pool]
    with threadpool_limits(limits=1,user_api='blas'):
        _,ra=s.duo.rank(a,pool)
        _,rb=s.duo.rank(b,pool)
    out=hybrid(ids,ra,rb,[f['movieId'] for f in ranked['alternate']])
    lookup={int(m):i for i,m in enumerate(ids)}
    return [dict(movieId=m,rank=i,seatA=int(ra[lookup[m]]),seatB=int(rb[lookup[m]]),
                 rankable=True,**s.titles[m]) for i,m in enumerate(out,1)]

def interleave(left,right,blocked):
    used=set(blocked);result=[]
    for pair in zip_longest(left,right):
        for method,m in zip(('ALS64','ItemKNN'),pair):
            if m is None or m in used:continue
            used.add(m); result.append((int(m),method))
            if len(result)==3:return result
    return result

class Taste:
    """Adapt development settings to explicit local stars; never treat 'seen' as negative."""
    def __init__(self):
        root=Path(__file__).resolve().parent
        with np.load(root/'taste.npz',allow_pickle=False) as z:
            ids=z['ids'];self.rate=z['rate'];self.basis=z['basis']
        if self.basis.shape!=(len(ids),32) or not np.isfinite(self.basis).all() or not ((self.rate>0)&(self.rate<1)).all():
            raise ValueError("Check the frozen preference basis.")
        self.col={int(m):i for i,m in enumerate(ids)}
        self.warm,self.new=json.loads((root/'coefficients.json').read_text())
    def compare(self,stars,targets):
        supported=[(self.col[m],int(r>=4)) for m,r in sorted(stars.items()) if m in self.col and r]
        n=len(supported); a,b,scale,beta,k=self.warm
        signal=None; weight=0; kind='Community only'
        if len(stars)==5 and n==5:
            _,a,slope,b=self.new
            a+=slope*(sum(r for j,r in supported)-3)
            kind="Five-rating adjustment"
        elif n>=5:
            pos,liked=zip(*supported)
            centered=np.asarray(liked,dtype=float)-self.rate[list(pos)]
            centered-=centered.mean()
            length=np.linalg.norm(centered)
            if length>1e-10:
                signal=(centered/length)@self.basis[list(pos)]
                weight=beta*n/(n+k)
                kind='History-weighted taste'
        estimates={}
        for m in targets:
            if m not in self.col or m in stars:continue
            i=self.col[m]; rate=float(self.rate[i])
            logit=a+b*log(rate/(1.-rate))
            if signal is not None:logit+=weight*float(signal@self.basis[i])/scale
            estimates[m]=round(100/(1+np.exp(-np.clip(logit,-30,30))),1)
        return dict(used=n,kind=kind,weight=round(weight,5),estimates=estimates)

class Tools:
    def __init__(self,s,scores,index):
        self.s=s;self.scores=scores;self.index=index
        self.lang={m:code for m,(code,_) in index.meta.items()}
        self.taste=Taste()
        self.counts=np.array([scores[int(m)][1] for m in index.ids])
        self.graph=None;self.reader=None
        # Only accept a valid directed, positive, source-row neighbour graph.
        with np.load(s.old.bundle,allow_pickle=False) as z:
            keys=set(z.files)
            ids=next((k for k in ['movie_ids','film_ids','movieIds','movieId'] if k in keys),None)
            def choose(names):
                return next((n for n in names if n in keys),None)
            nbr=choose(['neighbour_idx','neighbor_idx','neighbours','neighbors','knn_idx','knn_indices','knn_neighbors','knn_neighbours','indices','nbr_idx','item_neighbours','neighbour_indices','neighbor_indices','itemknn_idx'])
            key=choose(['weights','knn_weights','neighbour_weights','neighbor_weights','knn_sims','itemknn_weights','nbr_weights','similarities'])
            if s.duo.ready and ids and np.array_equal(z[ids].reshape(-1),s.duo.ids):
                N=len(s.duo.ids)
                if not nbr or not key:
                    def possible(kind):
                        names=[]
                        for name in sorted(keys-{ids,s.duo.key}):
                            if "user" in name.lower():continue
                            try:t=z[name]
                            except ValueError:continue
                            if t.shape==(N,100) and t.dtype.kind in kind:names.append(name)
                        return names[0] if len(names)==1 else None
                    nbr=nbr or possible("iu");key=key or possible("f")
                if nbr and key:
                    A,B=z[nbr],z[key]
                    if A.shape==B.shape==(N,100) and A.dtype.kind in 'iu' and np.isfinite(B).all() and np.all((B>=0)&(B<=1)):
                        ok=B>0
                        if np.all((A[ok]>=0)&(A[ok]<N)) and not np.any((A==np.arange(N)[:,None])&ok):
                            from scipy.sparse import csr_matrix
                            rr,cc=np.nonzero(ok);self.graph=csr_matrix((B[ok].astype(float),(rr,A[ok])),shape=(N,N))
                            self.graph.sort_indices()
        self.sources="ALS64 + ItemKNN" if self.graph is not None else ("ALS64" if s.duo.ready else "Genres and plots")
        print('Discovery |',self.sources,'| runtime catalogue:',len(CAT),'| taste basis:',len(self.taste.col),flush=True)
    def row(self,m,**kw):
        m=int(m);code=self.lang.get(m,'')
        policy,mins=CAT.get(m,('unknown',None))
        return dict(movieId=m,rankable=m in self.s.supported,**self.s.titles[m],lang=code,policy=policy,reserve=mins,**kw)

    def discoveries(self,liked,seen,base):
        s=self.s; never=set(liked+seen+base)
        if not liked:return []
        if s.duo.ready:
            d=s.duo
            idx=np.flatnonzero(np.array([20<=self.scores[int(m)][1]<=499 and m not in never for m in d.ids],dtype=bool))
            if not len(idx):return []
            with threadpool_limits(limits=1,user_api="blas"):
                order,_=d.rank(liked,idx)
            a=d.ids[idx[order[:3]]].tolist()
            b=[]
            if self.graph is not None:
                votes=np.asarray(self.graph[[d.pos[m] for m in set(liked)]].sum(axis=0)).ravel()
                cols=idx[votes[idx]>0]
                b=d.ids[cols[np.lexsort((d.ids[cols],-votes[cols]))[:3]]].tolist()
            selected=interleave(a,b,never)
        else:
            x=self.index
            js=[x.pos[m] for m in sorted(set(liked))]
            val=(x.G@x.G[js].T).toarray().mean(1)+(x.P@x.P[js].T).toarray().mean(1)
            eligible=np.flatnonzero((self.counts>=20)&(self.counts<500)&(val>0))
            rows=eligible[np.lexsort((x.ids[eligible],-val[eligible]))]
            selected=[(int(x.ids[i]),'Genres and plots') for i in rows if x.ids[i] not in never][:3]
        return [self.row(m,note=method+' · '+str(self.scores[m][1])+' ratings') for m,method in selected]

    def taste_summary(self,liked,seen,base,stars):
        def highlights(seq):return [dict(label=str(k),n=v) for k,v in Counter(seq).most_common(5) if k]
        years=[re.search(r'\((\d{4})\)\s*$',self.s.titles[m]['title']) for m in liked]
        return dict(genres=highlights(g for m in liked for g in tags(self.s.titles[m])),
            decades=highlights(str(int(y[1])//10*10)+'s' for y in years if y),
            languages=highlights(self.lang[m] for m in liked if self.lang.get(m)),
            n=len(liked),scores=self.taste.compare(stars,base),sources=self.sources,
            explore=self.discoveries(liked,seen,base))

    @lru_cache(maxsize=80)
    def neighbours(self,mid):
        x=self.index;j=x.pos[mid]
        a=(x.G@x.G[[j]].T).toarray().ravel()
        b=(x.P@x.P[[j]].T).toarray().ravel()
        v=.60*a+.40*b/(b+.18)
        if not a.any():v=b
        if not b.any():v=a
        hits=np.flatnonzero(v>0)
        return x.ids[hits[np.lexsort((x.ids[hits],-v[hits]))]].tolist()

