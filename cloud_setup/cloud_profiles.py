"""Studio Plus profile API for the exported site only. No SQLite or in-memory fallback."""
import os, base64, re, hashlib, secrets, time, json, threading
import ssl
from urllib import request as http, error
from flask import jsonify, request, g, abort
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from argon2.low_level import Type

TTL = 14 * 86400
COOKIE = '__Host-cineverse_v1'
LIMITS = {'liked':100,'seen':1000}
pw_hasher=PasswordHasher(time_cost=3,memory_cost=32768,parallelism=1,hash_len=32,salt_len=16,type=Type.ID)
dummy=pw_hasher.hash(secrets.token_urlsafe(32))
hash_slots=threading.BoundedSemaphore(2)
class Offline(Exception):
    pass
class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise Offline()
def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

class Postgres:
    def __init__(self,url,key):
        if not re.fullmatch(r'https://[a-z0-9]{10,48}\.supabase\.co',url):
            raise ValueError("Use the project HTTPS URL, not the database connection string.")
        if not re.fullmatch(r'sb_secret_[a-zA-Z0-9._-]{12,400}',key):
            raise ValueError("A server-only Supabase sb_secret_ key is required.")
        self.url=url+'/rest/v1/rpc/cineverse_v1'
        self._key=key
        self.net=http.build_opener(http.ProxyHandler({}),NoRedirect,http.HTTPSHandler(context=ssl.create_default_context()))
    def call(self,op,**data):
        try:
            req=http.Request(self.url,json.dumps(dict(op=op,payload=data),allow_nan=False).encode(),
                    headers={'apikey':self._key,'Content-Type':'application/json',
                             'User-Agent':'Cineverse-Flask/1.0','Accept':'application/json'})
            with self.net.open(req,timeout=12) as response:
                result=json.loads(response.read(1_000_000))
            if not isinstance(result,dict):raise Offline()
            return result
        except error.HTTPError as exc:
            exc.close()
            raise Offline('Supabase HTTP '+str(exc.code)) from None
        except (OSError,ValueError,TimeoutError,error.URLError,ConnectionError) as exc:
            raise Offline('Unable to reach the profile database ('+type(exc).__name__+').') from None
    @classmethod
    def environment(cls):
        return cls(os.environ.get('SUPABASE_URL','').strip().rstrip('/'),
                   os.environ.get('SUPABASE_SECRET_KEY','').strip())

def cloud_origin():
    for field in ('CV_HOST','SPACE_HOST','RENDER_EXTERNAL_HOSTNAME','RAILWAY_PUBLIC_DOMAIN'):
        host=os.environ.get(field,'').strip().lower()
        if host: break
    if len(host)>253 or '.' not in host or not all(re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in host.split('.')) or host.rsplit('.',1)[1].isdigit():
        raise RuntimeError('Set CV_HOST to your exact public HTTPS hostname, without scheme, path or port.')
    return 'https://'+host

def signed(token=None):
    token=token if token is not None else request.cookies.get(COOKIE,'')
    return digest(token) if re.fullmatch(r'[A-Za-z0-9_-]{43}',token) else ''

def fail(message,code=400):
    return jsonify(error=message),code

def payload():
    body=request.get_json(silent=True)
    if not isinstance(body,dict):abort(400)
    return body

def dbapi(op,**fields):
    from flask import current_app
    return current_app.extensions['cv_remote'].call(op,**fields)

def unavailable(_exc):
    return fail('The account database is unavailable. Reload before making changes. No local fallback.',503)

def conflict():
    return fail('Your library changed. Reload to see the latest choices.',409)

def expired():
    return fail('Session expired. Reload and sign in again.',401)

def protect(app,origin,marker):
    app.config.update(TRUSTED_HOSTS=[origin.partition('://')[2].split(':')[0]],
        MAX_CONTENT_LENGTH=256*1024, DEBUG=False, TESTING=False)
    @app.before_request
    def cloud_guard():
        g.cv_nonce=secrets.token_urlsafe(22)
        if request.host.lower()!=origin.partition('://')[2]:abort(403)
        if request.method not in ('GET','HEAD','OPTIONS'):
            if not request.is_json or request.headers.get('Origin')!=origin or any(request.headers.get(k)!=v for k,v in marker.items()) or request.headers.get('Sec-Fetch-Site','same-origin')!='same-origin':
                abort(403)
    @app.after_request
    def private_headers(r):
        if request.path.startswith('/api/') or request.path=='/':
            r.headers['Cache-Control']='private, no-store'
        r.headers['Referrer-Policy']='no-referrer'
        r.headers['X-Content-Type-Options']='nosniff'
        r.headers['X-Frame-Options']='DENY'
        nonce=getattr(g,'cv_nonce','')
        if r.mimetype=='text/html':
            r.headers['Content-Security-Policy']=("default-src 'self'; script-src 'self' 'nonce-"+nonce+
              "'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; img-src 'self' data: https:; "
              "font-src 'self' data: https://fonts.gstatic.com; connect-src 'self'; base-uri 'none'; object-src 'none'; "
              "form-action 'self'; frame-ancestors 'none'")
        return r
    app.register_error_handler(Offline,unavailable)

def profiles(app,base,titles,supported):
    import plus
    origin=app.config.get("CV_TEST_ORIGIN") or cloud_origin()
    local=origin=='http://127.0.0.1:5055'
    if not local and not origin.startswith('https://'):raise ValueError('HTTPS required')
    cookie='cv_staging_local' if local else COOKIE
    app.extensions['cv_cookie']=cookie
    if 'cv_remote' not in app.extensions:app.extensions['cv_remote']=Postgres.environment()
    protect(app,origin,plus.HEAD)

    def session_key():
        return signed(request.cookies.get(cookie,''))
    def respond(raw=None):
        if not raw or raw.get("error")=="expired":return jsonify(user=None,films=[])
        if 'user' not in raw or not isinstance(raw.get('films'),list):raise Offline()
        rows=[]
        for film in raw['films']:
            m=film['movieId']
            if m in titles:rows.append(dict(movieId=m,kind=film['kind'],rankable=m in supported,**titles[m]))
        return jsonify(user=raw['user'],revision=raw['revision'],films=rows)

    @app.get('/api/profile')
    def get_profile():
        key=session_key()
        return respond(dbapi('read',digest=key) if key else None)

    @app.post('/api/profile/<action>')
    def access(action):
        if action not in ('register','login','logout'):abort(404)
        form=payload()
        old=session_key()
        if action=='logout':
            if old:dbapi('logout',digest=old)
            res=respond()
            res.delete_cookie(cookie,path='/',httponly=True,samesite='Lax',secure=not local)
            return res
        name,pw=form.get('name'),form.get('password')
        if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_]{3,32}',name):
            return fail('Use 3-32 letters, digits or underscores for your username.')
        if not isinstance(pw,str) or not 15<=len(pw)<=128:
            return fail('Use a unique passphrase with 15-128 characters.')
        if old and dbapi('read',digest=old).get('user'):return fail('Sign out before changing accounts.',409)
        probe=dbapi('attempt',name=name,name_key=digest(name.lower()),action=action)
        if probe.get('error')=='slow':return fail('Too many attempts. Try again in a minute.',429)
        if probe.get('error'):raise Offline()
        if not hash_slots.acquire(timeout=3):return fail('Server busy. Please try again.',429)
        try:
            if action=='login':
                stored=probe.get('hash')
                try:ok=pw_hasher.verify(stored or dummy,pw)
                except (VerificationError,ValueError,TypeError):ok=False
                if not stored or not ok:return fail('Incorrect username or passphrase.',401)
            else:stored=pw_hasher.hash(pw)
        finally:hash_slots.release()
        token=secrets.token_urlsafe(32)
        result=dbapi(action,name=name,hash=stored,digest=digest(token),old=old)
        if result.get('error')=='taken':return fail('Username unavailable. Choose another or sign in.',409)
        if result.get('error')=='invalid':return fail('Incorrect username or passphrase.',401)
        if result.get('error'):raise Offline()
        res=respond(result)
        res.set_cookie(cookie,token,max_age=TTL,httponly=True,samesite='Lax',secure=not local,path='/')
        return res

    @app.post('/api/profile/save')
    def save():
        key=session_key()
        if not key:return expired()
        data=payload()
        changes=data.get('changes')
        if type(changes)!=list or not 1<=len(changes)<=1100:return fail('Check the number of changes.')
        updates={}
        for entry in changes:
            if type(entry)!=dict:return fail('Invalid film choice.')
            m=entry.get('movieId');kind=entry.get('kind')
            if type(m)!=int or m not in titles or m in updates or kind not in ('liked','seen','remove'):
                return fail('Unknown or duplicate film choice.')
            updates[m]=kind
        old=dbapi('read',digest=key)
        if old.get('error')=='expired':return expired()
        if old.get('error'):raise Offline()
        if type(data.get('revision'))!=int or old['user']!=data.get('user') or old['revision']!=data['revision']:return conflict()
        saved={e['movieId']:e['kind'] for e in old['films']}
        for mid,k in updates.items():
            saved.pop(mid,None)
            if k!='remove':saved[mid]=k
        for kind,limit in LIMITS.items():
            if sum(k==kind for k in saved.values())>limit:return fail(f'Limit: {limit} {kind} films.')
        new=dbapi('save',name=old['user'],revision=old['revision'],digest=key,
                  rows=[dict(movieId=m,kind=k) for m,k in saved.items()])
        if new.get('error')=='expired':return expired()
        if new.get('error')=='conflict':return conflict()
        if new.get('error'):raise Offline()
        return respond(new)

