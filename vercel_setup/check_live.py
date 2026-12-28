"""Only use on the Production domain you control, never a preview or an environment secret."""
import sys, json, re, time, ssl
from urllib import request, error
class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):raise ValueError('Use the direct primary Production domain (redirect refused).')
def expect(ok,why):
    if not ok:raise ValueError(why)
def run():
    if len(sys.argv)!=1:raise ValueError('No arguments: the script only prompts for your public site address.')
    url=input('Public Production URL (https://...vercel.app): ').strip().lower().rstrip('/')
    expect(re.fullmatch(r'https://[a-z0-9][a-z0-9-]{0,61}[a-z0-9]\.vercel\.app',url),'Enter the production .vercel.app HTTPS URL only, not a dashboard URL, key, subpath or preview.')
    op=request.build_opener(NoRedirect(),request.HTTPSHandler(context=ssl.create_default_context()))
    def fetch(route):
        req=request.Request(url+route,headers={'User-Agent':'Cineverse-Smoke/1','Cache-Control':'no-store'})
        with op.open(req,timeout=140) as res:
            expect(res.status==200,route+' did not return 200')
            return res.read(500_000)
    since=time.monotonic()
    home=fetch('/')
    expect(b'/static/plus/ui.js' in home and b'/static/plus/tools.js' in home,'The public domain did not return Studio Plus. Check the Production alias and Vercel protection.')
    print('PASS | Studio Plus homepage | %.1fs'%(time.monotonic()-since))
    expect(len(fetch('/static/plus/ui.js'))>1000 and len(fetch('/static/plus/tools.js'))>1000,'Missing static scripts.')
    print('PASS | Studio Plus scripts')
    ping=json.loads(fetch('/readyz'))
    expect(isinstance(ping,dict) and any(v=='ready' for v in ping.values()),'Check the database project and Production settings.')
    print('PASS | Flask reached the Supabase profile function')
    guest=json.loads(fetch('/api/profile'))
    expect(isinstance(guest,dict) and guest.get('user','missing') is None and guest.get('films')==[],'Guest library was not empty.')
    print('PASS | Clean guest boundary')
    print('CINEVERSE | PUBLIC READ CHECK PASSED; now test signup in a browser')
if __name__=='__main__':
    try:run()
    except error.HTTPError as exc: print('STOP | HTTP',exc.code,'| Check the primary URL and the matching Vercel runtime log.');sys.exit(1)
    except (OSError,error.URLError) as exc:print('STOP | Network, timeout or certificate problem:',type(exc).__name__);sys.exit(1)
    except (ValueError,TypeError) as exc:print('STOP |',str(exc)[:169]);sys.exit(1)
    except KeyboardInterrupt:sys.exit(1)

