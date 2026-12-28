"""Read ratings in batches and save one local aggregate per movie. No profile data."""
from datetime import datetime, timezone
from pathlib import Path
import csv
import gzip
import os
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'instance' / 'ratings' / 'movielens_2022.csv.gz'
CUTOFF = int(datetime(2022, 10, 1, tzinfo=timezone.utc).timestamp())
EXPECTED = 30_986_648
SOURCE = 'https://files.grouplens.org/datasets/movielens/ml-32m.zip'
HEAD = ['movieId', 'half_star_sum', 'rating_count', 'four_plus_count']
COLS = ['movieId', 'rating', 'timestamp']


def batches(src):
    # No extraction, no userId column, no tag or model files.
    import pandas as pd
    src = Path(src)
    if src.suffix.lower() == '.parquet':
        import pyarrow.parquet as pq
        for batch in pq.ParquetFile(src).iter_batches(batch_size=350000, columns=COLS):
            yield batch.to_pandas()
        return
    def stream(obj):
        yield from pd.read_csv(obj, usecols=COLS, chunksize=350000,
                               dtype={'movieId':'int64', 'rating':'float64','timestamp':'int64'})
    if src.suffix.lower()=='.zip':
        with zipfile.ZipFile(src) as z:
            found=[s for s in z.infolist() if s.filename in ('ml-32m/ratings.csv','ratings.csv')]
            if len(found)!=1 or found[0].file_size > 1800000000:
                raise ValueError('Expected an original MovieLens 32M ZIP containing ratings.csv.')
            with z.open(found[0]) as f:
                yield from stream(f)
    elif src.name.lower().endswith(('.csv','.csv.gz')):
        yield from stream(src)
    else:
        raise ValueError('Use ml-32m.zip, ratings.csv or a MovieLens ratings parquet file.')


def aggregate(sources):
    import pandas as pd
    from pandas.api.types import is_integer_dtype, is_datetime64_any_dtype
    import numpy as np
    stats = None
    read = 0
    for src in sources:
        print('Reading', Path(src).name, flush=True)
        for df in batches(src):
            if not set(COLS).issubset(df.columns) or df[COLS].isna().any().any():
                raise ValueError('Expected complete movieId, rating and timestamp columns.')
            t = df.timestamp
            if is_integer_dtype(t):
                if len(t) and (t.min()<0 or t.max()>10_000_000_000):
                    raise ValueError('Expected UTC timestamps in seconds.')
                mask = t < CUTOFF
            elif is_datetime64_any_dtype(t):
                mask = pd.to_datetime(t,utc=True) < pd.Timestamp('2022-10-01',tz='UTC')
            else:
                raise ValueError('Expected UTC seconds or a datetime column.')
            # Do not add any outcomes from the reserved year to the index.
            mid, stars = df.movieId[mask], df.rating[mask]
            if not len(mid): continue
            units = stars.to_numpy(dtype='float64') * 2
            if (not is_integer_dtype(mid) or mid.min()<1 or mid.max()>10_000_000
                    or not np.isin(units, np.arange(1,11)).all()):
                raise ValueError('Expected MovieLens IDs and 0.5 to 5.0 in half-star steps.')
            table = pd.DataFrame({'id':mid.to_numpy(), 'half':units.astype('int64'),
                                  'positive':(units>=8).astype('int64')})
            group=table.groupby('id',sort=False).agg(half_star_sum=('half','sum'),
                  rating_count=('half','size'),four_plus_count=('positive','sum'))
            stats=group if stats is None else stats.add(group,fill_value=0)
            previous=read
            read+=len(mid)
            if read//5_000_000!=previous//5_000_000:
                print(f'  {read:,} pre-cutoff ratings',flush=True)
    if stats is None: raise ValueError('No prior ratings found.')
    return stats.astype('int64').sort_index()


def verify(stats):
    counts=stats.rating_count
    eligible=counts>=20
    checks=[int(counts.sum()),int(eligible.sum()),int(counts[eligible].sum()),
            int(stats.four_plus_count[eligible].sum()),int((stats.four_plus_count[eligible]==0).sum())]
    if checks!=[EXPECTED,22_274,30_731_856,15_381_717,71]:
        raise ValueError(f'Snapshot mismatch: {checks}. Use the complete MovieLens 32M source or the original train and validation files only. Prior cache left alone.')


def read_scores(path=OUT, *, production=True):
    scores={}
    with gzip.open(path,'rt',encoding='ascii',newline='') as stream:
        rows=csv.reader(stream)
        if next(rows,None)!=HEAD:raise ValueError('Unexpected ratings format.')
        for row in rows:
            mid,units,n,likes=map(int,row)
            if (mid<=0 or mid in scores or not 0<n<=EXPECTED or not 0<=likes<=n
                    or not n+7*likes<=units<=7*n+3*likes):
                raise ValueError('Invalid film counts.')
            # Round the arithmetic mean to the nearest tenth, halves up.
            scores[mid]=((units*5+n//2)//n,n,likes)
    if production:
        supported=[(n,l) for v,n,l in scores.values() if n>=20]
        if (sum(n for _,n,_ in scores.values())!=EXPECTED or len(supported)!=22274
            or sum(n for n,l in supported)!=30731856 or sum(l for n,l in supported)!=15381717
            or sum(l==0 for n,l in supported)!=71):
            raise ValueError('Rebuild the ratings index with --setup.')
    return scores


def save(stats,out=OUT,*,production=True):
    if production: verify(stats)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent,delete=False) as tmp:
        temp=Path(tmp.name)
    try:
        with gzip.open(temp,'wt',encoding='ascii',newline='') as stream:
            writer=csv.writer(stream)
            writer.writerow(HEAD)
            writer.writerows(stats.itertuples(index=True,name=None))
        saved=read_scores(temp,production=production)
        if len(saved)!=len(stats):raise ValueError('Saved index length mismatch.')
        os.replace(temp,out)
        print(f'Ratings | {len(saved):,} films | {out.stat().st_size/1048576:.2f} MiB | {out}')
    finally:
        temp.unlink(missing_ok=True)


def locate():
    for folder in [ROOT/'artifacts'/'incoming',ROOT,Path.home()/'Downloads']:
        for rel in ('ml-32m.zip','ml-32m/ratings.csv','ratings.parquet','ratings.csv'):
            path=folder/rel
            if path.is_file() and (path.name not in ('ratings.csv','ratings.parquet') or folder==ROOT/'artifacts'/'incoming'):
                return path
    return None


def download(temp):
    from urllib.request import Request, urlopen
    print('Downloading official MovieLens 32M ZIP (239 MB, temporary). This can take a few minutes.',flush=True)
    with urlopen(Request(SOURCE,headers={'User-Agent':'CineverseStudy/1.0'}),timeout=100) as r, temp.open('wb') as f:
        if not r.geturl().startswith('https://') or r.status!=200: raise ValueError('A full HTTPS response is required.')
        n=0
        while block:=r.read(1024*1024):
            if n==0 and not block.startswith(b'PK\x03\x04'):raise ValueError('GroupLens did not return a ZIP archive.')
            n+=len(block)
            if n>260_000_000:raise ValueError('Unexpected archive size.')
            f.write(block)
            if n%(20*1024*1024)==0:print(f'  {n//1048576} MiB received',flush=True)
    if not zipfile.is_zipfile(temp):raise ValueError('Incomplete download.')


def setup(paths):
    if not paths and OUT.is_file():
        read_scores()
        print('Verified local ratings index. No download needed.')
        return
    if not paths:
        local=locate()
        if local: paths=[local]
    if paths:
        save(aggregate(paths))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'ml-32m.zip'
            download(f)
            save(aggregate([f]))
