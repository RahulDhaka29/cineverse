"""Run in the project root. Synthetic inputs only; no account in your live database."""
import secrets
import tempfile
from pathlib import Path

from flask import Flask
import cineverse as cv
from cv_profiles import profiles


def check(condition, label):
    if not condition:
        raise RuntimeError("CHECK FAILED: "+label)
    print("  PASS | "+label)


def main():
    client=cv.app.test_client()
    headers={"X-Cineverse":"studio"}
    check(client.get("/").status_code==200, "Studio page renders")
    for q in ["pokemon","star"]:
        result=client.get("/api/catalogue",query_string=dict(q=q)).get_json()
        n=result["total"]
        first=result['films']
        ids=[x["movieId"] for x in first]
        check(len(ids)==min(20,n),q+" first page: "+str(len(ids))+" / "+str(n))
        if n>20:
            second=client.get("/api/catalogue",query_string=dict(q=q,offset=20)).get_json()
            ids += [f['movieId'] for f in second['films']]
            check(len(ids)==len(set(ids))==min(40,n),q+" second page without repeats: "+str(len(ids)))
    mids=sorted(cv.supported)
    if cv.duo.ready:
        liked,other,seen,partner_seen=mids[:4]
        res=client.post('/api/pair',json=dict(likes=[liked],partner=[other],seen=[seen],partner_seen=[partner_seen]),headers=headers)
        check(res.status_code==200, "Two fresh profiles")
        for k,count in [('alternate',10),('shared',3)]:
            group=res.get_json()[k]
            ids={r['movieId'] for r in group}
            check(len(group)==len(ids)==count and ids.issubset(cv.supported) and not ids.intersection(mids[:4]),k+" list: distinct films, excluding both histories")
    else:
        print("  SKIP | Watch together: "+cv.duo.diagnostic)
    # Use a throwaway database. No real credentials needed.
    with tempfile.TemporaryDirectory() as tmp:
        demo=Flask('check')
        profiles(demo,Path(tmp),cv.titles,cv.supported)
        p=demo.test_client()
        def send(path,body):
            return p.post('/api/profile/'+path,json=body,headers=headers)
        creds={"name":"film_test","password":secrets.token_hex(16)}
        check(send("register",creds).status_code==200,"Register in temporary database")
        change=dict(user=creds['name'],revision=0,changes=[dict(movieId=mids[0],kind="liked"),dict(movieId=mids[1],kind="seen")])
        check(send("save",change).status_code==200,"Save Like and Seen")
        check(send("save",change).status_code==409,"Stale update blocked")
        check(send("logout",{}).status_code==200 and not p.get('/api/profile').get_json()['films'],"Sign out")
        check(send("login",dict(creds,password='not the correct passphrase')).status_code==401,"Reject incorrect passphrase")
        check(send("login",creds).status_code==200,"Sign back in")
        check({v['movieId']:v['kind'] for v in p.get('/api/profile').get_json()['films']}=={mids[0]:"liked",mids[1]:"seen"},"Recover both choices")
        check(not demo.test_client().get('/api/profile').get_json()['films'],"Guest isolation")
    print("CINEVERSE | LOCAL CHECKS COMPLETE. Review any SKIP above.")


if __name__=="__main__":
    main()
