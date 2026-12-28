"""Opt-in reranking of the real EqualRank top ten plus catalogue neighbours.
No user history, rating outcome, poster or live service is used to build the index.
"""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import csr_matrix
from sklearn.preprocessing import normalize

def tags(film):
    return tuple(g for g in (film.get('genres') or '').split('|')
                 if g and g not in ('(no genres listed)','IMAX'))

def friendly(name):
    import re
    s=re.sub(r'\s*\(\d{4}\)\s*$','',name)
    return re.sub(r'^(.*), (The|A|An)$',r'\2 \1',s) or name

import csv,gzip
from pathlib import Path
LANG=Path(__file__).resolve().parent/'app'/'cv_languages_v1.csv.gz'

def language_index(supported):
    from gallery_index import records
    # Re-validate both IDs at load. A title, a cast member or an overview isn't language data.
    out={}
    with gzip.open(LANG,'rt',encoding='ascii',newline='') as handle:
        rows=csv.reader(handle)
        if next(rows)!=['tmdb','imdb','language','tags']:raise ValueError('Unexpected language index.')
        table={int(tid):(int(i),code,set(gs.split('|'))-{''}) for tid,i,code,gs in rows}
    for m,im,t,*_ in records():
        if m not in supported or not t.isdigit() or not im.isdigit():continue
        r=table.get(int(t))
        if r and int(im)>0 and r[0]==int(im):out[m]=r[1:]
    return out

def preferred(ordered, scores, hi):
    """Promote competitive Hindi candidates before truncation. No language exclusions."""
    if not ordered:return []
    cutoff=.60*float(scores[ordered[0]])
    local=iter(i for i in ordered if hi[i] and scores[i]>=cutoff)
    general=iter(ordered)
    picked=[]; used=set()
    for k in range(min(10,len(ordered))):
        v=None
        if k%3!=2:
            v=next((i for i in local if i not in used),None)
        if v is None:v=next(i for i in general if i not in used)
        picked.append(v);used.add(v)
    return picked+[i for i in ordered if i not in used]

class Lens:
    """Rows are sorted supported movie IDs, never a position from the training bundle."""
    def __init__(self, supported, titles, art):
        self.ids=np.array(sorted(supported),dtype=np.int64)
        self.pos={int(mid):i for i,mid in enumerate(self.ids)}
        self.titles=titles
        self.genres=[tags(titles[m]) for m in self.pos]
        names=sorted({g for gs in self.genres for g in gs})
        cols={g:i for i,g in enumerate(names)}
        self.names=names
        self.masks={}
        rows,js=[],[]
        for r,gs in enumerate(self.genres):
            for g in set(gs):
                rows.append(r)
                js.append(cols[g])
        self.G=normalize(csr_matrix((np.ones(len(rows),dtype='float32'),(rows,js)),shape=(len(self.ids),len(names) or 1)))
        self.masks={g:(self.G[:,[i]].toarray().ravel()>0) for g,i in cols.items()}
        docs=[str((art.get(m) or {}).get('overview') or '')[:2200] for m in self.pos]
        self.P=csr_matrix((len(docs),1),dtype='float32')
        try:
            model=TfidfVectorizer(strip_accents='unicode',stop_words='english',min_df=3,max_df=.45,
                max_features=44000,sublinear_tf=True,token_pattern=r'(?u)\b[^\W\d_]{3,}\b',dtype=np.float32)
            self.P=model.fit_transform(docs).tocsr()
            self.words=model.get_feature_names_out()
        except ValueError as e:
            if not any(k in str(e) for k in ('no terms remain','empty vocabulary','max_df corresponds')):raise
            self.words=[]
        self.has_plot=np.diff(self.P.indptr)>0
        print(f'Compare | {len(self.ids):,} supported films | {self.has_plot.sum():,} plot vectors | {len(self.words):,} terms',flush=True)

        self.meta=language_index(self.pos)
        self.hindi=np.array([self.meta.get(m,('',()))[0]=='hi' for m in self.pos],dtype=bool)
        self.thrills=np.array([('Thriller' in self.genres[i] or 'Thriller' in self.meta.get(m,('',()))[1]) for i,m in enumerate(self.pos)],dtype=bool)
        self.action=np.array([('Action' in self.genres[i] or 'Action' in self.meta.get(m,('',()))[1]) for i,m in enumerate(self.pos)],dtype=bool)
        print(f'Mood | {len(self.meta):,} language matches | {self.hindi.sum():,} Hindi originals | {sum(self.hindi & self.thrills):,} Hindi thrillers',flush=True)

    def match(self, liked, seen, base, focus="", prefer=False):
        seeds=sorted(set(liked))
        blocked=set(seen)|set(seeds)
        original={int(m):k for k,m in enumerate(base,1)}
        if any(mid not in self.pos for mid in original) or set(original)&blocked or len(base)!=len(original):
            raise ValueError('Unexpected original ranking.')
        if not seeds or any(m not in self.pos for m in seeds):raise ValueError('Expected supported likes.')
        N=len(self.ids)
        S=len(seeds)
        # Avoid a 22k x 22k matrix. This app caps the profile at 100 liked films.
        mean=np.zeros(N,dtype='float64')
        best=np.zeros(N,dtype='float32')
        which=np.zeros(N,dtype='int32')
        hits=np.zeros(N,dtype='int32')
        g_trans=self.G.T.tocsr()
        p_trans=self.P.T.tocsr()
        for j,m in enumerate(seeds):
            a=self.pos[m]
            gs=(self.G[a]@g_trans).toarray().ravel()
            ps=(self.P[a]@p_trans).toarray().ravel()
            # Reduce isolated word coincidences. Missing plots provide no text signal.
            sim=.62*gs+.38*(ps/(ps+.18))
            if not self.has_plot[a]:sim=.78*gs
            if self.G.indptr[a]==self.G.indptr[a+1]:sim=ps/(ps+.18)
            improved=sim>best
            best[improved]=sim[improved]
            which[improved]=j
            hits+=gs>0
            mean+=sim/S
        content=.64*mean+.36*best
        bonus=np.zeros(N)
        for m,k in original.items():
            bonus[self.pos[m]]=.11*(11-k)/10
        value=content+bonus
        good=(best>0)&(value>=0.18)
        if blocked:
            good[[self.pos[m] for m in blocked if m in self.pos]]=False
        mask=np.ones(N,dtype=bool)
        if focus=='Thriller':
            mask=self.thrills
            if any(self.action[self.pos[m]] for m in seeds):value=value+.042*self.action
        elif focus:
            if focus not in self.masks or not any(self.masks[focus][self.pos[m]] for m in seeds):
                raise ValueError("Choose a genre from your liked films.")
            mask=self.masks[focus]
        good &= mask
        pool=np.flatnonzero(good)
        order=pool[np.lexsort((self.ids[pool],-value[pool]))]
        # Genre-only ties without a matching plot should not pick arbitrary IDs
        # from thousands of catalogue records. Retain the original picks on such ties.
        out=[]
        tie_counts={}
        for i in order:
            k=round(float(content[i]),6)
            tie_counts[k]=tie_counts.get(k,0)+1
        def encode(i):
            m=int(self.ids[i])
            seed=seeds[int(which[i])]
            j=self.pos[seed]
            shared=[g for g in self.genres[j] if g in self.genres[i]]
            overlap=self.P[[i]].multiply(self.P[[j]]).tocsr()
            strongest=sorted(zip(overlap.indices,overlap.data),key=lambda p:(-p[1],p[0]))
            terms=[str(self.words[k]) for k,w in strongest[:3] if w>0]
            return {'movieId':m,'title':self.titles[m]['title'],'genres':self.titles[m]['genres'],
                    'rankable':True,'rank':len(out)+1,'evidence':{
                       'seed':self.titles[seed]['title'],'seedId':seed,'genres':shared,
                       'terms':terms,'genreLikes':int(hits[i]),'likes':S,'originalRank':original.get(m)}}
        eligible=[int(i) for i in order if int(self.ids[i]) in original or tie_counts[round(float(content[i]),6)]<=15]
        if prefer:
            promoted=preferred(eligible,value,self.hindi)
            eligible=promoted
        for i in eligible:
            out.append(encode(i))
            if len(out)==10:break
        keep={f['movieId'] for f in out}
        for m,k in original.items():
            if len(out)==10: break
            if m not in keep and mask[self.pos[m]]:
                out.append(dict(movieId=m,rank=len(out)+1,rankable=True,**self.titles[m],
                                evidence=dict(originalRank=k,fallback=True)))
        for f in out:
            m=int(f["movieId"]);mi=self.pos[m]
            f["lang"]=self.meta.get(m,("",()))[0]
            f["thriller"]=bool(self.thrills[mi])
            f["action"]=bool(self.action[mi])
        return out
