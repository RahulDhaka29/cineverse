"""CINEVERSE Studio Plus -> isolated cloud build. Run from the project root, without secrets."""
import sys, os, re, ast, shutil, importlib.util, tempfile, datetime, zipfile
from pathlib import Path
sys.dont_write_bytecode = True
KIT=Path(__file__).resolve().parent
ROOT=Path.cwd().resolve()
def need(ok,why):
    if not ok:raise ValueError(why)
def source(p):
    return p.read_text(encoding='utf-8-sig')
def one(mask):
    choices=sorted(f for f in ROOT.glob(mask) if f.is_file())
    need(len(choices)==1,'Expected one file: '+mask+'; found '+str(len(choices)))
    return choices[0].relative_to(ROOT).as_posix()
def emit(root,path,content):
    p=root/path
    need(not p.exists(),'Duplicate path: '+path)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(content,encoding='utf-8',newline='\n')
def fetch(path):
    p=ROOT/path
    need(p.is_file(),'Missing runtime file: '+str(path))
    need(not p.is_symlink() and p.resolve().is_relative_to(ROOT),'Not a regular project file: '+str(path))
    return p

def prepare(out):
    def copy(path):
        p=fetch(path)
        dst=out/path
        dst.parent.mkdir(parents=True,exist_ok=True)
        need(not dst.exists(),'Duplicate path '+path)
        shutil.copyfile(p,dst)
    print('1. Inspecting the Studio Plus release. No credentials or account files needed.')
    for path in ('plus.py','cineverse.py','app/__init__.py','app/services/ranker.py','release_preview.py',
                 'app/static/plus/ui.js','app/templates/studio_plus.html','cvplus/extras.py','cv_profiles.py'):
        fetch(path)
    need('sqlite3' in source(ROOT/'cv_profiles.py'),'Not the expected local Studio Plus profile API.')
    # Import only the project release helper to reproduce its tested first-tab choice.
    spec=importlib.util.spec_from_file_location('cv_build_release', ROOT/'release_preview.py')
    preview=importlib.util.module_from_spec(spec)
    sys.path.insert(0,str(ROOT))
    spec.loader.exec_module(preview)
    transform=next((getattr(preview,n,None) for n in ['make_preview_ui','make_preview_ui_js','preview_ui'] if callable(getattr(preview,n,None))),None)
    if not transform:
        transform=next((getattr(preview,n) for n in dir(preview) if 'preview' in n and 'ui' in n and callable(getattr(preview,n))),None)
    need(transform,'Unexpected release_preview.py. This kit requires the Studio Plus preview.')
    ui=transform(source(ROOT/'app/static/plus/ui.js'))
    ui=ui.replace('LOCAL ACCOUNT','SAVED ACCOUNT').replace('saved films on this computer','films saved in your account')
    ui=ui.replace('your installed ranker','the original ranker')
    need('X-Cineverse' in ui and '/api/profile' in ui and 'data.films' in ui,'Unrecognized profile UI. Do not deploy.')
    emit(out,'app/static/plus/ui.js',ui)
    template=source(ROOT/'app/templates/studio_plus.html')
    need('<script>' in template,'Unexpected script tags in studio_plus.html.')
    template=template.replace('<script>',"""<script nonce="{{ g.cv_nonce }}">""")
    template=template.replace('this local demo','this demo').replace('this CINEVERSE server','your account in our hosted database')
    template=re.sub(r'(<p id="rules"[^>]*>).*?(</p>)',r'\1Use 3–32 English letters, digits or underscores. Choose a unique 15–128 character demo passphrase. No password reset. Your username, passphrase hash, sessions and saved choices are stored by CINEVERSE.\2',template,flags=re.S)
    emit(out,'app/templates/studio_plus.html',template)
    for rel in sorted(set(re.findall(r'/static/([A-Za-z0-9_./-]+\.(?:js|css|svg|png|ico))',template))):
        need('..' not in rel and not rel.startswith('/'),'Unexpected template asset')
        if rel!='plus/ui.js':copy('app/static/'+rel)
    need((out/'app/static/plus/tools.js').is_file(),'Missing Plus tools.')
    # No copying entire folders: use a fixed list of runtime sources only.
    for path in ['plus.py','cineverse.py','mood.py','ratings.py','variety.py','gallery.py',
                 'gallery_index.py','cv_mood.py','cv_lens.py','cv_pair.py','cv_scores.py',
                 'app/__init__.py','app/services/ranker.py','cvplus/__init__.py','cvplus/find.py',
                 'cvplus/plans.py','cvplus/features.py']:
        copy(path)
    for path in ['app/services/__init__.py','compare.py']:
        if (ROOT/path).is_file():copy(path)
    text=source(ROOT/'cvplus/extras.py')
    validator=next(d for d in ast.parse(text).body if isinstance(d,ast.FunctionDef) and d.name=='validate')
    emit(out,'cvplus/extras.py',ast.get_source_segment(text,validator)+'\n\n'+source(KIT/'cloud_extras.py'))
    for ours,remote in [('cloud_profiles.py','cv_profiles.py'),('cloud_entry.py','cloud_entry.py'),
                         ('cloud_requirements.txt','requirements.txt'),('Dockerfile','Dockerfile'),
                         ('gunicorn_conf.py','gunicorn_conf.py'),('Space.md','README.md')]:
        emit(out,remote,source(KIT/ours))
    print('2. Copying film data only (not local profiles, raw ratings or the full model).')
    model=one('artifacts/*ranker*.npz')
    with zipfile.ZipFile(ROOT/model) as z:
        names=z.namelist()
        need(all(re.fullmatch('[A-Za-z0-9_]+[.]npy',key) and not re.search('user|uid|token|password|session|profile|secret|private',key,re.I) for key in names),
             'Unexpected arrays in film-only ranker. Stop for review.')
        need(any(k in names for k in ('movie_ids.npy','film_ids.npy','movieIds.npy','movieId.npy')),'No film axis found.')
    need((ROOT/model).stat().st_size<32*1024**2,'Unexpected model size; verify the film-only export.')
    for name in [model,('artifacts/incoming/movies.parquet' if (ROOT/'artifacts/incoming/movies.parquet').is_file() else one('artifacts/**/movies.parquet')),one('app/cv_*lang*.csv.gz'),
                 'gallery-data/ids.csv.gz',one('instance/gallery/plots*.json.gz'),
                 one('instance/ratings/movielens*.csv.gz'),one('cvplus/*runtime*.parquet'),
                 'cvplus/coefficients.json',one('cvplus/*aste.npz')]:copy(name)
    for f in ('README.txt','MovieLens-terms.txt'):
        if (ROOT/'gallery-data'/f).is_file():copy('gallery-data/'+f)
    for p in out.rglob('*.py'):
        code=source(p)
        compile(code,str(p.relative_to(out)),'exec')
        need('import sqlite3' not in code and 'sqlite3.connect(' not in code,'Local database code detected: '+p.name)
    # Exclude any file a future run might create, except the exact files just built.
    files=sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file())
    need(not any(re.search(r'\.sqlite|(^|/)\.env|\.db$|notebooks/|\.venv/|\.git/|(^|/)profiles/',s,re.I) for s in files),'Non-runtime files found.')
    for f in files:
        need(re.fullmatch(r'[a-zA-Z0-9._/-]+',f) is not None,'Unexpected runtime filename.')
        need((out/f).stat().st_size<95*1024**2,'Oversized runtime file: '+f)
    all_files=files+['.gitignore','.dockerignore']
    parents=sorted({q.as_posix() for f in files for q in Path(f).parents if str(q)!='.'})
    emit(out,'.gitignore','*\n'+''.join('!/'+q+'/\n' for q in parents)+''.join('!/'+f+'\n' for f in all_files))
    emit(out,'.dockerignore','**\n'+''.join('!'+f+'\n' for f in all_files))
    return len(all_files)
def main():
    need(len(sys.argv)==1,'Run prepare.py without options or credentials, from your project root.')
    need(ROOT.name.lower() not in ('cloud_setup','downloads'),'Open the project root in PowerShell.')
    name='CINEVERSE-cloud-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dest=ROOT.parent/name
    with tempfile.TemporaryDirectory(prefix='cv-build-',dir=ROOT.parent) as t:
        out=Path(t)/'export'
        out.mkdir()
        count=prepare(out)
        size=sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
        need(not dest.exists(),'Choose a different output location.')
        out.rename(dest)
    print('3. Separate export: %s files | %.1f MiB' % (count,size/1048576))
    print('   Folder:',dest)
    print('   Guest: browser | Signed in: remote PostgreSQL only | Original files unchanged.')
    print('CINEVERSE | CLOUD COPY READY (offline only, not deployed or connected)')
if __name__=='__main__':
    try:main()
    except Exception as err:
        print('STOP |',type(err).__name__,str(err)[:320])
        raise SystemExit(1)

