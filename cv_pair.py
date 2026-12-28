"""Two fresh profiles. No historical user IDs or user factors are required."""
import numpy as np
from threadpoolctl import threadpool_limits

class Pair:
    def __init__(self,bundle):
        self.ready=False
        self.diagnostic="No unambiguous film factor matrix found."
        with np.load(bundle,allow_pickle=False) as z:
            idkey=next((k for k in ('movie_ids','film_ids','movieIds','movieId') if k in z),None)
            if idkey is None:return
            ids=np.asarray(z[idkey],dtype=np.int64).reshape(-1)
            if len(set(ids))!=len(ids):return
            choices=[]
            for k in z.files:
                if k==idkey or 'user' in k.lower() or 'weight' in k.lower():continue
                try:
                    a=z[k]
                except ValueError:
                    continue
                if a.ndim!=2 or not np.issubdtype(a.dtype,np.floating):continue
                if a.shape==(64,len(ids)): a=a.T
                if a.shape==(len(ids),64) and np.isfinite(a).all():
                    choices.append((k,a))
            if len(choices)!=1:
                self.diagnostic += " Bundle fields: "+", ".join(z.files)
                return
            self.key,mat=choices[0]
        self.ids=ids
        self.pos={int(m):i for i,m in enumerate(ids)}
        self.V=np.ascontiguousarray(mat,dtype=np.float64)
        with threadpool_limits(limits=1,user_api='blas'):
            self.base=self.V.T@self.V + 0.1*np.eye(self.V.shape[1])
        self.ready=True

    def rank(self,likes,eligible):
        # Exact implicit ALS fold-in; binary liked events have confidence 20.
        # Seen-only films are exclusions, not training labels.
        y=self.V[[self.pos[m] for m in sorted(set(likes))]]
        u=np.linalg.solve(self.base + 19*(y.T@y),20*y.sum(axis=0))
        scores=self.V[eligible]@u
        ordered=np.lexsort((self.ids[eligible],-scores))
        r=np.empty(len(ordered),dtype=np.int64)
        r[ordered]=np.arange(1,len(ordered)+1)
        return ordered,r

    def suggest(self,likes,other,seen):
        excluded=set(likes)|set(other)|set(seen)
        pool=np.flatnonzero(~np.isin(self.ids,list(excluded)))
        m=self.ids[pool]
        with threadpool_limits(limits=1,user_api='blas'):
            one,ra=self.rank(likes,pool)
            two,rb=self.rank(other,pool)
        # First seat starts, skip duplicates; skip whole inputs to both lists.
        drawn=[]
        for a,b in zip(one,two):
            for item in (a,b):
                if item not in drawn:drawn.append(item)
                if len(drawn)==10:break
            if len(drawn)==10:break
        # Minimise the mean rank. Worse member rank then movieId break equal sums.
        shared=np.lexsort((m,np.maximum(ra,rb),ra+rb))[:3]
        def encode(indices):
            return [dict(movieId=int(m[i]),rank=j,seatA=int(ra[i]),seatB=int(rb[i]))
                    for j,i in enumerate(indices,1)]
        return dict(alternate=encode(drawn),shared=encode(shared))
