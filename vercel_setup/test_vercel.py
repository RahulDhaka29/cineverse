"""Private rehearsal using the cloud kit's tests and the new main.py, not a network server."""
from pathlib import Path
import os,sys,re,importlib.util
sys.dont_write_bytecode=True
def check(expr,why):
    if not expr:raise ValueError(why)
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def main():
    site,probe=[Path(s).resolve() for s in sys.argv[1:]]
    check(site.name=='CINEVERSE-cloud-vercel-test' and (site/'main.py').is_file() and probe.name=='check_export.py','Use prepare_vercel.py instead.')
    os.chdir(site)
    sys.path.insert(0,str(site))
    import main as live
    # Gate previews even if someone mistakenly supplies secrets.
    check(live.app.test_client().get('/').status_code==404,'Preview must not expose the app.')
    os.environ['VERCEL_ENV']='production'
    check(live.load_site().test_client().get('/').status_code==503,'Missing cloud configuration should fail closed.')
    original=probe.read_text(encoding='utf-8-sig')
    domain=re.search(r"""https://([a-zA-Z0-9.-]+)""",original)
    check(domain is not None,'Incorrect check_export.py version.')
    primary=domain.group(1)
    os.environ.update(VERCEL_PROJECT_PRODUCTION_URL=primary, SUPABASE_URL='https://mock.invalid',
                      SUPABASE_SECRET_KEY='invalid_offline_marker')
    os.environ.pop('CV_HOST',None)
    import cv_profiles as remote
    class NoNetwork:
        def call(self,*a,**kw):raise AssertionError('Test must not reach a database.')
    remote.Postgres.environment=classmethod(lambda cls:NoNetwork())
    live.app=live.load_site()
    from cloud_entry import app
    check(live.app is app,'Not running the tested WSGI target.')
    c=app.test_client()
    base='https://'+primary
    check(c.get('/healthz',base_url=base).status_code==200,'Health probe failed.')
    check(c.get('/',base_url='https://outside.example.test').status_code in (400,403),'Unexpected host accepted.')
    import plus
    wrong={**plus.HEAD,'Origin':'https://outside.example.test'}
    check(c.post('/api/profile/register',json={},base_url=base,headers=wrong).status_code==403,'Wrong origin accepted.')
    print('PASS | Production domain, preview boundary, missing config and cross-site guard',flush=True)
    qa=load(probe,'original_cv_export_check')
    os.environ['CV_HOST']=primary
    sys.argv=[str(probe),str(site)]
    qa.main()
    check(not list(site.rglob('*.sqlite*')),'Unexpected SQLite file.')
    print('PASS | Production entrypoint used; no cloud key required or contacted')
if __name__=='__main__':main()

