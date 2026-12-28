def library(app,s):
    from cv_profiles import signed, dbapi, expired, conflict, payload, fail, Offline
    from flask import request, jsonify
    @app.route('/api/profile/extras',methods=['GET','POST'])
    def extras():
        key=signed(request.cookies.get(app.extensions['cv_cookie'],''))
        if not key:return expired()
        if request.method=='POST':
            data=payload()
            if type(data.get('rev'))!=int or not 0<=data["rev"]<2**63 or not isinstance(data.get('user'),str):return conflict()
            try: rows=validate(data.get('entries'),s.titles)
            except ValueError as e:return fail(str(e))
            rows=[dict(movieId=m,watch=bool(w),stars=v) for m,(w,v) in rows.items()]
            out=dbapi("save_extras",digest=key,name=data["user"],revision=data["rev"],rows=rows)
        else:out=dbapi("extras",digest=key)
        if out.get('error')=='expired':return expired()
        if out.get('error')=='conflict':return conflict()
        if out.get('error') or 'entries' not in out:raise Offline()
        return jsonify(user=out['user'],rev=out['rev'],entries=out['entries'])
