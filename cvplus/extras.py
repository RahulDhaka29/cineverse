"""Companion library. No training histories. Use Studio's existing, server-verified login."""
from contextlib import closing
import hashlib,sqlite3,time
from flask import request, jsonify
from cv_profiles import COOKIE

def validate(data,titles):
    if type(data)!=list or len(data)>2000:raise ValueError('Keep at most 2,000 entries in the extra library.')
    rows={}
    for x in data:
        if type(x)!=dict:raise ValueError('Invalid library row.')
        m=x.get('movieId'); w=x.get('watch'); r=x.get('stars')
        if type(m)!=int or m not in titles or m in rows or type(w)!=bool or type(r)!=int or not 0<=r<=5:
            raise ValueError("Check the film and choose 1–5 stars, or clear the rating.")
        if w or r:rows[m]=(int(w),r)
    return rows

def library(app,s):
    file=s.DB_HOME/'profiles.sqlite3'
    def connect():
        c=sqlite3.connect(file,timeout=7);c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        return c
    with closing(connect()) as db,db:
        db.executescript("""
          CREATE TABLE IF NOT EXISTS plus_rev(uid INTEGER PRIMARY KEY REFERENCES accounts(uid) ON DELETE CASCADE,rev INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS plus_library(
             uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE, mid INTEGER NOT NULL,
             watch INTEGER NOT NULL CHECK(watch IN(0,1)),stars INTEGER NOT NULL CHECK(stars BETWEEN 0 AND 5),
             PRIMARY KEY(uid,mid));
        """)
    @app.route('/api/profile/extras',methods=['GET','POST'])
    def extras():
        save=request.method=='POST'
        data=request.get_json(silent=True) if save else {}
        if not isinstance(data,dict):return jsonify(error="Use a library object."),400
        with closing(connect()) as db,db:
            db.execute("BEGIN IMMEDIATE" if save else "BEGIN")
            key=hashlib.sha256(request.cookies.get(COOKIE,'').encode()).hexdigest()
            acct=db.execute("""SELECT a.uid,a.name,COALESCE(x.rev,0) rev FROM accounts a JOIN logins l
                      ON l.uid=a.uid LEFT JOIN plus_rev x ON a.uid=x.uid
                      WHERE l.digest=? AND l.deadline>?""",(key,int(time.time()))).fetchone()
            if not acct:return jsonify(error="Session expired. Reload before saving."),401
            uid=acct['uid'];rev=acct['rev']
            if save:
                if type(data.get('rev'))!=int or data.get('user')!=acct['name'] or data['rev']!=rev:
                    return jsonify(error="Your watchlist changed. Reload this tab before saving."),409
                try:delta=validate(data.get('entries'),s.titles)
                except ValueError as e:return jsonify(error=str(e)),400
                db.execute("DELETE FROM plus_library WHERE uid=?",(uid,))
                db.executemany('INSERT INTO plus_library VALUES(?,?,?,?)',[(uid,k,*v) for k,v in delta.items()])
                rev+=1
                db.execute("INSERT INTO plus_rev VALUES (?,?) ON CONFLICT(uid) DO UPDATE SET rev=excluded.rev",(uid,rev))
            entries=[dict(movieId=m,watch=bool(w),stars=r) for m,w,r in db.execute(
                "SELECT mid,watch,stars FROM plus_library WHERE uid=? ORDER BY rowid",(uid,)) if m in s.titles]
            return jsonify(user=acct['name'],rev=rev,entries=entries)

