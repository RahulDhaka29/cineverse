"""Run manually on your PC, outside the deployment copy. Never put a secret in a command."""
import sys, os, secrets, getpass, warnings, types, re
from pathlib import Path
sys.dont_write_bytecode=True
ORIGIN='https://profile-check.example.test'
def check(test,what):
    if not test:raise RuntimeError(what)
def run(remote, make_app=None, ids=(1,2,3,4), origin=ORIGIN):
    import cv_profiles as auth
    import plus
    from flask import Flask
    from cvplus.extras import library
    def fresh():
        if make_app:return make_app()
        server=Flask('probe')
        server.extensions['cv_remote']=remote
        server.config['CV_TEST_ORIGIN']=origin
        titles={mid:{'title':'Test','genres':'Drama'} for mid in ids}
        auth.profiles(server,None,titles,set(ids))
        library(server,types.SimpleNamespace(titles=titles))
        return server
    def send(c,where,data=None,expect=200,foreign=False):
        headers={**plus.HEAD,'Origin':'https://elsewhere.example' if foreign else origin}
        kw={} if data is None else {'json':data}
        r=c.open('/api/profile'+where,method='GET' if data is None else 'POST',headers=headers,base_url=origin,**kw)
        check(r.status_code==expect,'Unexpected response to '+(where or 'profile')+': HTTP '+str(r.status_code))
        return r
    check(remote.call('ping').get('protocol')==1,'Unexpected database protocol.')
    print('PASS | Profile database reachable')
    name='cvqa_'+secrets.token_hex(10)
    login={'name':name,'password':secrets.token_urlsafe(28)}
    app=fresh()
    first=app.test_client()
    key=None;created=False
    def extract(c,server):
        c1=c.get_cookie(server.extensions['cv_cookie'],domain=origin.split('://')[1])
        check(c1 and c1.secure and c1.http_only,'Secure sign-in cookie missing.')
        return auth.digest(c1.value)
    try:
        check(send(first,'').json['user'] is None,'Expected guest.')
        send(first,'/register',login,403,True)
        send(first,'/register',dict(name=name,password='short'),400)
        start=send(first,'/register',login)
        created=True
        key=extract(first,app)
        check(start.json['user']==name and not start.json['films'],'New account not empty.')
        other=app.test_client()
        send(other,'/register',{**login,'name':name.upper()},409)
        send(other,'/login',dict(name=name,password=secrets.token_urlsafe(23)),401)
        print('PASS | Registration, duplicate name, wrong passphrase, cross-site write rejected')
        changes=[dict(movieId=ids[0],kind='liked'),dict(movieId=ids[1],kind='seen')]
        request=dict(user=name,revision=start.json['revision'],changes=changes)
        send(other,'/save',request,401)
        send(first,'/save',request)
        send(first,'/save',request,409)
        entries=[dict(movieId=ids[2],watch=True,stars=0),dict(movieId=ids[3],watch=False,stars=5)]
        rev=send(first,'/extras').json['rev']
        extra=dict(user=name,rev=rev,entries=entries)
        send(first,'/extras',extra)
        send(first,'/extras',extra,409)
        print('PASS | Like, seen, watchlist, five stars, stale writes and guest boundary')
        # A different Flask instance and a client without the original cookie.
        next_app=fresh()
        second=next_app.test_client()
        check(send(second,'').json['user'] is None,'Session leak.')
        found=send(second,'/login',login).json
        key=extract(second,next_app)
        check(found['user']==name and {p['movieId']:p['kind'] for p in found['films']}=={ids[0]:'liked',ids[1]:'seen'},'History not restored.')
        check(send(second,'/extras').json['entries']==entries,'Extra library not restored.')
        print('PASS | Fresh app + second browser restored all four choices')
        send(first,'/logout',{})
        check(send(first,'').json['user'] is None,'Logout failed.')
        check(send(second,'').json['user']==name,'Second session damaged by logout.')
        print('PASS | Sign-out of one browser preserves the other')
    finally:
        if created:
            check(key and remote.call('remove_probe',name=name,digest=key).get('deleted') is True,
                  'Test account cleanup failed. Review only the new cvqa_ account in your dedicated test project.')
            print('PASS | Random probe removed, no personal profiles touched')

def main():
    if len(sys.argv)!=2:raise ValueError('Pass only the path to the newly exported cloud folder.')
    folder=Path(sys.argv[1]).resolve()
    check((folder/'cloud_entry.py').is_file() and (folder/'cv_profiles.py').is_file() and folder.name.startswith('CINEVERSE-cloud-'),'Select the generated export folder, not the project.')
    sys.path.insert(0,str(folder))
    import cv_profiles as auth
    check(hasattr(auth,'Postgres'),'Check cloud export version.')
    print('Use your NEW dedicated Supabase project only, after running 01_profiles.sql.')
    print('This check creates and then removes a temporary test profile. No film data or real accounts are uploaded.')
    check(sys.stdin.isatty(),'Use an interactive terminal, not a redirected input.')
    url=input('Supabase project URL (https://...supabase.co): ').strip().rstrip('/')
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        key=getpass.getpass('Server-only secret key (hidden): ').strip()
    db=auth.Postgres(url,key)
    run(db)
    print('CINEVERSE | DATABASE TEST PASSED (not a public deployment)')
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('Cancelled.');sys.exit(1)
    except ModuleNotFoundError as exc:print('Missing package:',exc.name,'| See START-HERE.txt.');sys.exit(1)
    except (ValueError,RuntimeError) as exc:print('STOP |',str(exc)[:170]);sys.exit(1)
    except Exception as exc:print('STOP |',type(exc).__name__,'| Check the SQL setup and project status. Do not share secrets.');sys.exit(1)

