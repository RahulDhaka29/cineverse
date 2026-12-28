"""Offline only. Launch from C:\\Projects\\CINEVERSE using your existing .venv.
Creates a new sibling directory. Never reads the original SQLite profiles or real credentials.
"""
from __future__ import annotations
import os, sys, re, ast, json, shutil, tempfile, datetime, subprocess, inspect, importlib.util
from pathlib import Path, PurePosixPath
sys.dont_write_bytecode=True
ROOT=Path.cwd().resolve()
KIT=Path(__file__).resolve().parent
LIMIT=500_000_000
LINUX_REFERENCE=408371621
def failif(bad,why):
    if bad:raise ValueError(why)
def read(p):
    return p.read_text(encoding='utf-8-sig')
def choose():
    failif(not (ROOT/'plus.py').is_file() or not (ROOT/'cloud_setup'/'check_export.py').is_file(),
           r'Open PowerShell in C:\Projects\CINEVERSE, not in the staging folder.')
    failif(len(sys.argv)>2,'Use prepare_vercel.py with zero arguments or the exported folder only.')
    if len(sys.argv)==2: p=Path(sys.argv[1]).resolve()
    else:
        candidates=[p for p in sorted(ROOT.parent.glob('CINEVERSE-cloud-*'),reverse=True)
                    if p.is_dir() and (p/'cloud_entry.py').is_file()]
        failif(not candidates,'No cloud export found. Run cloud_setup\\prepare.py.')
        p=candidates[0]
    failif(p.parent!=ROOT.parent or not p.name.startswith('CINEVERSE-cloud-'),
           'Expected the separate CINEVERSE-cloud-... export folder, not your main project.')
    return p

def manifest(site):
    # Only the exact runtime file allow-list from the original cloud builder.
    # Skip all unknown files, including local caches, scripts, DBs and .env files.
    rules=read(site/'.gitignore').splitlines()
    failif(not rules or rules[0].strip()!='*','Missing the original cloud export file list.')
    files=[line[2:].strip() for line in rules if line.startswith('!/') and not line.endswith('/')]
    failif(not 28<=len(files)<=105 or len(files)!=len(set(files)),'Unexpected export file list.')
    must=['app/services/ranker.py','app/templates/studio_plus.html','cv_profiles.py','cloud_entry.py',
          'plus.py','cineverse.py','requirements.txt','cvplus/extras.py']
    failif(set(must)-set(files),'Choose a complete Studio Plus cloud export.')
    keep=[]
    skip={'Dockerfile','gunicorn_conf.py','README.md','requirements.txt','.dockerignore','.gitignore'}
    for path in sorted(files):
        if path in skip or re.fullmatch(r'gunicorn[_a-z]*\.py',path):continue
        f=site/path
        failif(not re.fullmatch(r'[A-Za-z0-9_./-]+',path) or any(part.startswith('.') or not part for part in path.split('/')) or
            not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(site),'Review missing or unsafe path: '+path)
        name=path.lower()
        failif(re.search(r'(^|/)(profiles?|sessions?|accounts?|studio_db|auth_db|notebooks?|\.env|secrets?|credentials?|venv)(/|[.])',name)
               or re.search(r'\.(sqlite[0-9]*|db|pem|pfx|key|ipynb|sql|zip|pkl|pickle|env|log|pyc|csv|tar|pt|onnx)([.-]|$)',name) and not name.endswith('.csv.gz'),
               'Non-runtime path rejected: '+path)
        data_patterns=(r'artifacts/[a-z0-9_-]*ranker[a-z0-9_-]*\.npz',r'artifacts/(?:[\w-]+/)*movies\.parquet',
             r'gallery-data/[\w-]+(?:\.csv\.gz|\.txt)',r'instance/gallery/[\w-]+\.json\.gz',
             r'instance/ratings/[\w-]+\.csv\.gz',r'app/[\w-]+\.csv\.gz',
             r'cvplus/[\w-]+\.(?:parquet|npz|json)')
        ok=(path.endswith('.py') or re.fullmatch(r'app/(static|templates)/[a-zA-Z0-9_./-]+\.(js|css|svg|html|ico|png)',path)
            or any(re.fullmatch(p,name) for p in data_patterns))
        failif(not ok, 'Unexpected runtime path. Stop for review: '+path)
        failif(f.stat().st_size>=95*1024*1024,'Unexpected large file: '+path)
        if name.endswith(('.py','.js','.css','.html','.json','.svg','.txt')):
            code=read(f)
            failif(bool(re.search(r"sb_secret_[a-zA-Z0-9._-]{12,}|postgres(?:ql)?://[^\s/]+:[^\s/@]+@|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY",code)),
                   'Possible credential in '+path+'. Do not upload.')
            if name.endswith('.py'):
                tree=ast.parse(code,path)
                failif(any((isinstance(n,ast.Import) and any(v.name=='sqlite3' for v in n.names)) or (isinstance(n,ast.ImportFrom) and n.module=='sqlite3') for n in ast.walk(tree)), 'Local SQLite code detected: '+path)
        keep.append(path)
    profile=read(site/'cv_profiles.py')
    failif(not all(word in profile for word in ['SUPABASE_SECRET_KEY','SUPABASE_URL','CV_HOST','TRUSTED_HOSTS','sb_secret_','set_cookie','argon2']),'Cloud account layer missing or wrong.')
    failif('sqlite3.connect(' in read(site/'cvplus/extras.py'),'Local library is still active.')
    return keep

def build(site,out):
    names=manifest(site)
    for rel in names:
        dst=out/rel
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(site/rel,dst)
    # Keep the two recommendation methods and all film data intact.
    def add(name,source):
        failif((out/name).exists(),'Unexpected duplicate file: '+name)
        (out/name).write_text(source,encoding='utf-8',newline='\n')
        names.append(name)
    add('main.py',read(KIT/'vercel_entry.py'))
    add('requirements.txt',read(KIT/'vercel_requirements.txt'))
    add('.python-version','3.12\n')
    add('vercel.json',json.dumps({'$schema':'https://openapi.vercel.sh/vercel.json',
                                  'framework':'flask','regions':['bom1']},indent=2)+'\n')
    # git: explicitly re-include parents and expected files only. Vercel CLI is run
    # from this new, isolated copy, not from a folder containing a .venv or secrets.
    parents=sorted({q.as_posix() for f in names for q in PurePosixPath(f).parents if str(q)!='.'})
    add('.gitignore','*\n'+''.join('!/'+q+'/\n' for q in parents)+''.join('!/'+f+'\n' for f in sorted(names+['.gitignore','.vercelignore'])))
    add('.vercelignore','''.git/
.vercel/
.env*
**/.env*
*.key
*.pem
*.sqlite*
*.db
*.db-*
*.ipynb
*.log
.venv/
venv/
cloud_setup/
notebooks/
instance/studio/
node_modules/
__pycache__/
**/__pycache__/
*.pyc
**/*.pyc
''')
    return names

def main():
    site=choose()
    print('1. Selected cloud export:',site,flush=True)
    target=ROOT.parent/('CINEVERSE-vercel-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    with tempfile.TemporaryDirectory(prefix='cv-vstage-',dir=ROOT.parent) as tmp:
        out=Path(tmp)/'CINEVERSE-cloud-vercel-test'
        out.mkdir()
        names=build(site,out)
        size=sum((out/f).stat().st_size for f in names)
        print('2. Allowlisted web copy | %d files | %.2f MiB of app and assets'%(len(names),size/2**20))
        print('   Reference Linux dependency install + this copy: %.1f MB decimal, before Vercel overhead.'%((LINUX_REFERENCE+size)/1e6))
        if size+LINUX_REFERENCE>=LIMIT-15_000_000:
            print('   CAUTION | Little standard bundle headroom. Measure on Vercel before sharing.')
        print('3. Checking the actual model, template, static files and both top tens. No network DB or user accounts.',flush=True)
        probe=KIT/'test_vercel.py'
        safe_env={k:v for k,v in os.environ.items() if not k.upper().startswith(('VERCEL_','SUPABASE_','CV_HOST','FLASK_','PYTHONPATH','BLAS_'))}
        safe_env['PYTHONUTF8']='1'
        safe_env['PYTHONDONTWRITEBYTECODE']='1'
        test=subprocess.run([sys.executable,'-B',str(probe),str(out),str(ROOT/'cloud_setup'/'check_export.py')],env=safe_env,cwd=out)
        failif(test.returncode!=0,'Staging checks failed. Do not deploy. Review the output above.')
        actual=sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file())
        failif(actual!=sorted(names),'The app wrote unexpected files during startup. Stop for review.')
        failif(target.exists(),'Existing staging directory; no changes made.')
        out.rename(target)
    print('Vercel directory:',target)
    print('CINEVERSE | VERCEL COPY PASSED (offline, nothing uploaded)')
if __name__=='__main__':
    try:main()
    except Exception as err:
        print('STOP |',type(err).__name__,str(err)[:220]);raise SystemExit(1)

