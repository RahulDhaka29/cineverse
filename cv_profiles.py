"""Loopback demo profiles. Guest choices never need a profile."""
from pathlib import Path
import hashlib
import secrets
import sqlite3
import time
import re
from contextlib import closing
from flask import request, jsonify, g, abort
from werkzeug.security import generate_password_hash, check_password_hash

TTL = 14 * 86400
COOKIE = 'cv_studio_session'
METHOD = 'scrypt:32768:8:3'
LIMITS = {"liked": 100, "seen": 1000}

def profiles(app, base, titles, supported):
    base = Path(base)
    base.mkdir(exist_ok=True, parents=True)
    if not (base/'.gitignore').exists():
        (base/'.gitignore').write_text('*\n',encoding='utf-8')
    file=base/'profiles.sqlite3'
    def connect():
        c=sqlite3.connect(file,timeout=7)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        return c

    with closing(connect()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
          uid INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
          hashed TEXT NOT NULL, created INTEGER NOT NULL, rev INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS picks (
          uid INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
          movie INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('liked','seen')),
          changed INTEGER NOT NULL, PRIMARY KEY(uid,movie));
        CREATE TABLE IF NOT EXISTS logins(
          digest TEXT PRIMARY KEY, uid INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
          deadline INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(time INTEGER NOT NULL);
        """)
    dummy=generate_password_hash(secrets.token_hex(24),method=METHOD)

    def db():
        if 'profile_db' not in g:
            g.profile_db=connect()
        return g.profile_db
    @app.teardown_appcontext
    def disconnect(_err):
        conn=g.pop('profile_db',None)
        if conn is not None:conn.close()

    def cookie_id():
        t = request.cookies.get(COOKIE,'')
        return hashlib.sha256(t.encode()).hexdigest()
    def current():
        return db().execute("""SELECT a.uid,a.name,a.rev FROM accounts a JOIN logins l
            ON l.uid=a.uid WHERE l.digest=? AND l.deadline>?""",(cookie_id(),int(time.time()))).fetchone()
    def body():
        v=request.get_json(silent=True)
        if not isinstance(v,dict):abort(400)
        return v
    def fail(msg,status=400):
        return jsonify(error=msg),status
    def profile(row):
        if not row:return jsonify(user=None,films=[])
        picks = [dict(movieId=r['movie'],kind=r['kind'],rankable=r['movie'] in supported,**titles[r['movie']])
                 for r in db().execute("SELECT movie,kind FROM picks WHERE uid=? ORDER BY changed,movie",(row['uid'],))
                 if r['movie'] in titles]
        return jsonify(user=row['name'],revision=row['rev'],films=picks)

    @app.before_request
    def demo_guard():
        # Loopback only. Reject unsolicited cross-origin writes, including simple form posts.
        if request.host.split(':',1)[0].lower() not in ('127.0.0.1','localhost'):
            abort(403)
        if request.method not in ('GET','HEAD','OPTIONS'):
            if (not request.is_json or request.headers.get('X-Cineverse')!='studio' or
                request.headers.get('Sec-Fetch-Site','same-origin')!='same-origin' or
                request.headers.get('Origin',request.host_url.rstrip('/'))!=request.host_url.rstrip('/')):
                abort(403)
    @app.after_request
    def headers(r):
        if request.path.startswith('/api/profile') or request.path=='/':
            r.headers['Cache-Control']='private, no-store'
        r.headers['X-Content-Type-Options']='nosniff'
        r.headers['X-Frame-Options']='DENY'
        r.headers['Referrer-Policy']='no-referrer'
        return r

    @app.get('/api/profile')
    def get_profile():
        return profile(current())

    @app.post('/api/profile/<action>')
    def access(action):
        if action not in ('register','login','logout'):abort(404)
        data=body()
        conn=db()
        if action=='logout':
            with conn:conn.execute('DELETE FROM logins WHERE digest=?',(cookie_id(),))
            res=profile(None)
            res.delete_cookie(COOKIE,httponly=True,samesite='Strict')
            return res
        if current():return fail("Sign out before changing accounts.",409)
        name,pw=data.get("name"),data.get("password")
        if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_]{3,32}',name):
            return fail("Use 3–32 letters, numbers or underscores for your username.")
        if not isinstance(pw,str) or not 15<=len(pw)<=128:
            return fail("Use a passphrase of 15–128 characters.")
        now=int(time.time())
        with conn:
            conn.execute("DELETE FROM attempts WHERE time<?",(now-60,))
            if conn.execute('SELECT count(*) FROM attempts').fetchone()[0]>=12:
                return fail("Too many attempts. Wait one minute and try again.",429)
            rid=conn.execute("INSERT INTO attempts VALUES(?)",(now,)).lastrowid
        if action=='login':
            row=conn.execute("SELECT uid,hashed FROM accounts WHERE name=?",(name,)).fetchone()
            checked=check_password_hash(row['hashed'] if row else dummy,pw)
            if not row or not checked:return fail("Username or password is incorrect.",401)
            uid=row['uid']
        else:
            hashed=generate_password_hash(pw,method=METHOD)
        token=secrets.token_urlsafe(32)
        try:
            with conn:
                if action=='register':
                    uid=conn.execute("INSERT INTO accounts(name,hashed,created) VALUES(?,?,?)",(name,hashed,now)).lastrowid
                conn.execute('DELETE FROM attempts WHERE rowid=? AND time=?',(rid,now))
                conn.execute('DELETE FROM logins WHERE deadline<=? OR digest=?',(now,cookie_id()))
                conn.execute("INSERT INTO logins VALUES(?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),uid,now+TTL))
        except sqlite3.IntegrityError:
            return fail("That username is unavailable. Try another or sign in.",409)
        res=profile(conn.execute('SELECT uid,name,rev FROM accounts WHERE uid=?',(uid,)).fetchone())
        res.set_cookie(COOKIE,token,max_age=TTL,httponly=True,samesite='Strict',secure=request.is_secure)
        return res

    @app.post('/api/profile/save')
    def save():
        pay=body()
        entries=pay.get('changes')
        if not isinstance(entries,list) or not 1<=len(entries)<=1100:return fail('Invalid changes.')
        delta={}
        for item in entries:
            if not isinstance(item,dict):return fail('Invalid change.')
            mid,k=item.get('movieId'),item.get('kind')
            if type(mid) is not int or mid not in titles or mid in delta or k not in ('seen','liked','remove'):
                return fail('Unknown or duplicate film choice.')
            delta[mid]=k
        conn=db()
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            user=current()
            if not user:return fail('Your session ended. Reload and sign in again.',401)
            if user['name']!=pay.get('user') or user['rev']!=pay.get('revision'):
                return fail("Your library changed in another tab. Reload to see the latest choices.",409)
            uid=user['uid']
            before=dict(conn.execute('SELECT movie,kind FROM picks WHERE uid=?',(uid,)).fetchall())
            after=before.copy()
            for m,k in delta.items():
                if k=='remove':after.pop(m,None)
                else:after[m]=k
            for k,maximum in LIMITS.items():
                if sum(v==k for v in after.values())>maximum:
                    return fail(f"Limit: {maximum} {k} films. Remove one before adding another.")
            ts=time.time_ns()
            for i,(m,k) in enumerate(delta.items()):
                if k=='remove':conn.execute('DELETE FROM picks WHERE uid=? AND movie=?',(uid,m))
                else:
                    conn.execute('''INSERT INTO picks(uid,movie,kind,changed) VALUES(?,?,?,?)
                        ON CONFLICT(uid,movie) DO UPDATE SET kind=excluded.kind,changed=excluded.changed''',(uid,m,k,ts+i))
            conn.execute('UPDATE accounts SET rev=rev+1 WHERE uid=?',(uid,))
            result=profile(current())
        return result
