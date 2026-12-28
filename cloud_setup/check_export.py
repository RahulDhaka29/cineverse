"""Offline rehearsal only. Does not connect to Supabase or run a listening server."""
from pathlib import Path
import os, re, sys
sys.dont_write_bytecode=True
def ensure(ok,reason):
    if not ok:raise ValueError(reason)
def main():
    ensure(len(sys.argv)==2,'Give the newly exported directory as the only argument.')
    folder=Path(sys.argv[1]).resolve()
    ensure(folder.name.startswith('CINEVERSE-cloud-') and (folder/'cloud_entry.py').is_file(),'Use the cloud copy, not your main CINEVERSE folder.')
    os.chdir(folder)
    sys.path.insert(0,str(folder))
    os.environ.update(CV_HOST='offline.example.test',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    import cv_profiles as auth
    class NoNetwork:
        def call(self,*args,**kwargs):
            raise AssertionError('Unexpected database request in the offline check.')
    auth.Postgres.environment=classmethod(lambda cls: NoNetwork())
    import cloud_entry as release
    app=release.app
    base='https://offline.example.test'
    with app.test_client() as c:
        def get(path):return c.get(path,base_url=base)
        home=get('/')
        ensure(home.status_code==200,'Home did not render.')
        nonce=home.headers.get('Content-Security-Policy','').partition("'nonce-")[2].split("'")[0]
        page=home.get_data(as_text=True)
        ensure(nonce and 'nonce="'+nonce+'"' in page,'Home script policy missing.')
        for rel in re.findall(r'''["'](/static/[^"'\s]+)''',page):
            ensure(get(rel).status_code==200,'Missing static file: '+rel)
        ensure(get('/api/profile').get_json()['user'] is None,'Expected guest mode.')
        ensure(get('/api/catalogue?q=star').status_code==200,'Search failed.')
        print('PASS | Homepage, static files, guest profile and search')
        params={'liked':[208433,107707,101640],'seen':[],'focus':'','preferHindi':False}
        headers={**release.plus.HEAD,'Origin':base}
        ensure(c.post('/api/lens',json=params,base_url=base).status_code==403,'Expected origin guard.')
        reply=c.post('/api/lens',headers=headers,json=params,base_url=base)
        results=reply.get_json(silent=True) or {}
        ensure(reply.status_code==200 and results.get('status')=='ok' and not results.get('message'),'The comparison API did not return both lists.')
        lists=[v for v in results.values() if isinstance(v,list) and len(v)==10 and all(isinstance(row,dict) and 'movieId' in row for row in v)]
        ensure(len(lists)>=2,'Both top tens are required.')
        for rows in lists[:2]:
            ids={f['movieId'] for f in rows}
            ensure(len(ids)==10 and not ids.intersection(params['liked']),'Repeated or already-liked result.')
        print('PASS | Both top tens, exclusions and request guard')
    ensure(not list(folder.rglob('*.sqlite*')),'Local database detected. Stop here.')
    print('CINEVERSE | EXPORTED APP CHECK PASSED (offline, sign-in not tested)')
if __name__=='__main__':
    try:main()
    except ModuleNotFoundError as e:
        print('Missing module:',e.name,'| See START-HERE.txt.');sys.exit(1)
    except Exception as e:
        print('STOP |',type(e).__name__,str(e)[:210]);sys.exit(1)

