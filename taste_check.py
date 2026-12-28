"""Smoke test the installed personal ranker, not its accuracy. No profile edits or re-fitting."""
from itertools import combinations
from pathlib import Path
from cv_scores import OUT,read_scores
import cineverse as s

def demo():
    scores=read_scores() if OUT.exists() else {}
    available=s.supported
    def lookup(names):
        return [m for t in names for m in available if s.titles[m]['title']==t]
    war=lookup(['War (2019)'])
    extra=lookup(['Dhoom (2004)','Don (2006)','Mission: Impossible - Fallout (2018)',
                   'Mission: Impossible (1996)','GoldenEye (1995)','John Wick (2014)'])
    contrast=lookup(['Toy Story (1995)','Finding Nemo (2003)','Ratatouille (2007)',
                     'Monsters, Inc. (2001)','Shrek (2001)'])
    if len(war)!=1 or len(extra)<2 or len(contrast)<3:
        raise RuntimeError('Check the supported movie IDs and titles in your installed catalogue.')
    client=s.app.test_client()
    def run(liked,seen=()):
        r=client.post('/api/recommend',json={'liked':liked,'seen':list(seen)},headers={'X-Cineverse':'studio'})
        data=r.get_json() or {}
        if r.status_code!=200 or data.get('status')!='ok':
            raise ValueError('Recommendation call failed: '+str(data.get('error',r.status_code)))
        films=data.get('films') or data.get('movies') or data.get('recommendations') or []
        ids=[int(f['movieId']) for f in films]
        if len(ids)!=10 or len(set(ids))!=10 or not set(ids)<=available or set(ids).intersection(liked+list(seen)):
            raise ValueError('Expected 10 distinct supported films without repeats of liked/seen titles.')
        return ids
    examples={'A':war,'B':war+extra[:2],'C':contrast[:3]}
    lists={}
    for key,liked in examples.items():
        print('\n'+key+' | '+', '.join(s.titles[m]['title'] for m in liked))
        for m in liked:
            if m in scores:
                _,n,high=scores[m]
                print(f'  movieId {m}: {n:,} historical ratings, {high:,} at 4 or above')
        lists[key]=run(liked)
        for pos,m in enumerate(lists[key],1):
            print(f'  {pos:>2}.',s.titles[m]['title'])
    print()
    if lists['A']!=run(war):print('REVIEW | Repeated requests had different order.')
    else:print('PASS | Same War input, same ordered results')
    run(war,[lists['A'][0]])
    print('PASS | Seen pick excluded from refreshed top 10')
    for a,b in combinations(lists,2):
        shared=set(lists[a])&set(lists[b])
        print(f'  {a} vs {b}: {len(shared)}/10 films shared; same first pick: {lists[a][0]==lists[b][0]}')
    if lists['A']==lists['C'] or lists['B']==lists['C']:
        print('REVIEW | Different seeds returned identical lists. Check ID mapping, fallback and profile construction.')
    print('Sensitivity check only. Overlap and genre similarity do not measure future user satisfaction.')


if __name__=='__main__':demo()
