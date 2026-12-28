r"""CINEVERSE Studio Plus: local release preview (not a public server).

Save beside plus.py, stop the regular app and run:
    .\.venv\Scripts\python.exe .\release_preview.py
Use a fresh private browser window. No model refit, file patch or preference migration.
Normal browser actions use the same profile database as Plus. Do not run both at once.
"""
from pathlib import Path
import sys
import argparse
import os

import time
import gc

ROOT = Path(__file__).resolve().parent
JS = ROOT / "app" / "static" / "plus" / "ui.js"
MIB = 1024 ** 2

def ensure(ok, explanation):
    if not ok:
        raise RuntimeError(explanation)

def make_preview_ui(source):
    """Patch only the copy served in this process. Fail closed on unknown versions."""
    def change(old, new):
        nonlocal source
        ensure(source.count(old)==1, "Unexpected Studio Plus UI. Original files untouched. Run plus.py instead.")
        source = source.replace(old,new,1)

    # Start from the same unfiltered mix that was judged, not the variety toggle.
    change('lensChoice=false;varied=false;preferHindi=false;',
           'lensChoice=true;varied=false;preferHindi=false;')
    change('lensData=r;if(r.message){lensChoice=false;preferHindi=false;}',
           """if(!r.message && !lensGenre && (!Array.isArray(r.mix) || !r.mix.length)){
    r={...r,message:"No similar picks available. Showing the original list.",mix:[],options:[]};
   }
   lensData=r;if(r.message){lensChoice=false;preferHindi=false;varied=false;}""")
    # Both methods and their existing explanations remain available.
    source = source.replace("The first list uses your installed ranker.", "The original list uses your installed ranker.")
    return source

def memory():
    """Working set in MiB, one local process; not a host limit or total server cost."""
    try:
        if os.name=="nt":
            import ctypes as c
            from ctypes import wintypes as w
            class Metrics(c.Structure):
                _fields_=[("cb",w.DWORD),("faults",w.DWORD)]+[
                    (x,c.c_size_t) for x in ("peak","rss","ppPeak","pp","npPeak","np","file","filePeak")]
            kernel=c.WinDLL("kernel32")
            kernel.GetCurrentProcess.restype=w.HANDLE
            read=kernel.K32GetProcessMemoryInfo
            read.argtypes=[w.HANDLE,c.POINTER(Metrics),w.DWORD]
            read.restype=w.BOOL
            m=Metrics()
            m.cb=c.sizeof(m)
            if read(kernel.GetCurrentProcess(),c.byref(m),m.cb):
                return f"{m.rss/MIB:.1f} MiB now | {m.peak/MIB:.1f} MiB peak so far"
        stats={}
        with open("/proc/self/status",encoding="ascii",errors="replace") as src:
            for line in src:
                if line.startswith(("VmRSS:","VmHWM:")):
                    stats[line.split(":")[0]]=int(line.split()[1])/1024
        return f"{stats['VmRSS']:.1f} MiB now | {stats['VmHWM']:.1f} MiB peak so far"
    except (AttributeError, KeyError, ValueError, OSError, ImportError):
        return "unavailable; use the system process monitor"

def inventory():
    print("Local size estimates (not an upload list):")
    for label, parent, patterns in (
        ("Flask app", "app", ("*.py","*.html","*.js","*.css","*.gz","*.webp","*.png","*.jpg","*.woff2")),
        ("Plus assets and code","cvplus",("*.py","*.npz","*.parquet","*.json")),
        ("Film model and catalogue","artifacts",("*ranker*.npz","movies.parquet")),
        ("Gallery index","gallery-data",("*.csv.gz",)),
        ("Plots and ratings summaries","instance",("gallery/plots*.gz","ratings/*.csv.gz"))):
        folder=ROOT/parent
        paths={p for mask in patterns for p in folder.rglob(mask) if p.is_file() and not p.is_symlink()}
        print(f"  {label:<31} {sum(p.stat().st_size for p in paths)/MIB:8.2f} MiB")
    print("Not counted: profiles, notebooks, environment and raw ratings. No files uploaded.")

def create_local_preview():
    from flask import Response
    import cineverse as s
    import plus
    ui=make_preview_ui(JS.read_text(encoding='utf-8-sig'))
    scores=plus.read_scores()
    ensure({m for m,(_,n,_) in scores.items() if n>=20}==set(s.supported),
           "Supported ID mismatch. Check the ratings installation.")
    idx=plus.Lens(s.supported,s.titles,s.art)
    app=plus.mount(s,scores,idx)
    @app.get('/static/plus/ui.js')
    def preview_script():
        return Response(ui,content_type="text/javascript; charset=utf-8",headers={"Cache-Control":"no-store"})

    with app.test_client() as c:
        root=c.get("/")
        served=c.get("/static/plus/ui.js")
        ensure(root.status_code==200 and b"/static/plus/ui.js" in root.data and
               served.status_code==200 and served.data==ui.encode("utf-8"), "Could not confirm the preview page.")
        likes=[208433,107707,101640]
        body={"liked":likes,"seen":[],"focus":"","preferHindi":False}
        reply=c.post('/api/lens',headers=plus.HEAD,json=body)
        data=reply.get_json(silent=True) or {}
        ensure(reply.status_code==200 and data.get("status")=="ok" and not data.get("message"),
               "Local comparison failed. Run plus.py --check and check your ratings and plot index.")
        for role in ("base","mix"):
            ids=[row['movieId'] for row in data[role]]
            ensure(len(ids)==10 and len(set(ids))==10 and not set(ids).intersection(likes), "Check "+role+" results.")
        print("PASS | Local page, in-memory UI and two top 10s (War, Dhoom, Don)")
        print("Original method:",data.get("method") or "EqualRank")
        for label,role in (("More like these","mix"),("Original","base")):
            print("  "+label+" | "+" / ".join(f["title"] for f in data[role][:3]))
    return app

def main():
    parser=argparse.ArgumentParser(description="Local CINEVERSE launch rehearsal. Not a public server.")
    parser.add_argument("--port",type=int,default=5000)
    parser.add_argument("--check",action="store_true",help="Stop after the startup and response checks")
    args=parser.parse_args()
    if not 1024<=args.port<=65535:parser.error("Choose a local port from 1024 to 65535.")
    ensure(JS.is_file() and (ROOT/"plus.py").is_file(),"Place this script in the CINEVERSE folder beside plus.py.")
    os.chdir(ROOT)
    print("CINEVERSE | LOCAL PREVIEW | More like these first | original model unchanged")
    print("Python",sys.version.split()[0])
    inventory()
    start=time.perf_counter()
    app=create_local_preview()
    gc.collect()
    print("Startup through first recommendation: %.1f seconds"%(time.perf_counter()-start))
    print("Local Python process:",memory())
    print("Local preview only. Public hosting still needs a host configuration and persistent profiles.")
    if args.check:return
    print(f"Open http://127.0.0.1:{args.port}/ in a private window. Ctrl+C stops the preview.")
    app.run(host="127.0.0.1",port=args.port,debug=False,use_reloader=False)

if __name__=="__main__":
    try:
        main()
    except (OSError,RuntimeError,KeyError,ImportError,AttributeError) as err:
        print("PREVIEW STOPPED |",str(err)[:260])
        print("No source file was edited. Use plus.py for the previous UI.")
        sys.exit(1)
