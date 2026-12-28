"""Keyless, ID-matched film metadata for a local CINEVERSE research demo."""
import csv
import gzip
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "gallery-data" / "ids.csv.gz"
LOCAL = ROOT / "instance" / "gallery"
PLOTS = LOCAL / "plots-v1.json.gz"
SOURCE = "https://api.kaggle.com/v1/datasets/download/asaniczka/tmdb-movies-dataset-2023-930k-movies"
DATA_PAGE = "https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies"
CDN = "https://image.tmdb.org/t/p/"
ORIGINS = "https://static.tvmaze.com/uploads/images/original_untouched/148/370639.jpg"
FEATURED = {
    109487: "When crops fail on Earth, a former pilot crosses the galaxy looking for another home. Relativity puts a price on the journey: time with his daughter.",
    2571: "A hacker who calls himself Neo follows a stranger out of the world he knows and discovers who built it, and why.",
    79132: "Cobb makes a living stealing secrets from dreams. To get home to his children, he has to pull off the reverse: plant an idea without leaving a trace.",
    5618: "When her parents are turned into pigs, Chihiro takes a job in a bathhouse for spirits. Her first challenge is holding on to her own name.",
    318: "In a prison where almost everything can be traded, an accountant serving a life sentence strikes up a friendship with the man who can get him anything.",
    58559: "Batman, a prosecutor and a police lieutenant are close to breaking Gotham's mob. The arrival of the Joker turns their alliance into a test of trust.",
    1270: "Marty accidentally lands in the middle of his parents’ teenage romance. He needs them to fall for each other before he can return to 1985.",
    2959: "A sleepless office worker finds an unlikely friend on a flight. The underground club they start soon has an agenda of its own.",
    1196: "With the Empire closing in on his friends, Luke travels to a swamp planet to train with an elusive Jedi master.",
    4993: "Frodo sets out from the Shire carrying a ring too dangerous to keep. Eight companions join him on the way to the one place it can be destroyed.",
    1198: "An archaeologist and a resourceful former partner race an expedition across continents to recover the lost Ark of the Covenant.",
    6371: "Ash and Pikachu meet two legendary guardians in the canals of Alto Mare. A pair of thieves is after the treasure that protects the city.",
    108056: "Red sets out with Charmander to complete the Kanto Pokédex, but an old rival and Team Rocket keep getting in the way.",
    4241: "A little girl’s wish turns a town into crystal. When Entei takes Ash’s mother, Ash and his friends venture inside the strange new world.",
    174533: "A little girl’s wish turns a town into crystal. When Entei takes Ash’s mother, Ash and his friends venture inside the strange new world.",
    3799: "A collector upsets the balance between three legendary birds. Ash must travel between islands to restore calm to the sea.",
    132650: "Mewtwo has found a refuge for the clones on a remote mountain, but Team Rocket has tracked them down. Ash and Pikachu arrive just as the refuge comes under threat.",
    3054: "An invitation to a mysterious island brings Ash face to face with Mewtwo, a powerful clone determined to challenge its creators."
}

def records():
    with gzip.open(INDEX, "rt", encoding="utf-8", newline="") as stream:
        it = csv.reader(stream)
        if next(it)[:3] != ["movieId","imdbId","verifiedTmdb"]:
            raise ValueError("Unexpected gallery ID index")
        for mid, imdb, tid, poster, backdrop, minutes in it:
            yield int(mid), imdb, tid, poster, backdrop, minutes

def load(supported):
    plots = {}
    if PLOTS.is_file():
        with gzip.open(PLOTS, "rt", encoding="utf-8") as f:
            plots = json.load(f)
    # Local artwork takes precedence for demonstrations on restricted networks.
    custom = {int(p.stem):p.name for p in (LOCAL/"posters").glob("*.jpg")
              if p.stem.isascii() and p.stem.isdigit() and str(int(p.stem))==p.stem}
    artwork = {}
    for mid, imdb, tid, poster, backdrop, minutes in records():
        if mid not in supported:
            continue
        def image(path, size):
            if re.fullmatch(r"/[A-Za-z0-9_-]+\.(jpg|png|webp)", path):
                return CDN + size + path
        card = {"imdb": "https://www.imdb.com/title/tt" + imdb.zfill(7) + "/" if imdb.isdigit() and int(imdb)>0 else None,
                "poster": image(poster, "w500"),
                "backdrop": image(backdrop, "w1280"),
                "minutes": int(minutes) if minutes.isdigit() else None,
                "overview": FEATURED.get(mid) or plots.get(tid) or ""}
        if mid == 108056 and imdb == "3218680":
            card.update(poster=ORIGINS, credit="TVmaze")
        if mid in custom:
            card["poster"] = f"/gallery/local/{mid}.jpg"
        artwork[mid] = card
    return artwork

def import_plots(source=None):
    """Stream a local ZIP or a public Kaggle download. No ratings or models required."""
    LOCAL.mkdir(parents=True,exist_ok=True)
    wanted = {tid for _,_,tid,*_ in records() if tid}
    def extract(archive):
        out = {}
        csv.field_size_limit(4_000_000)
        with zipfile.ZipFile(archive) as z:
            names = [k for k in z.namelist() if re.fullmatch(r"TMDB_movie_dataset_v\d+\.csv",k.rsplit("/",1)[-1],re.I)]
            if len(names)!=1 or z.getinfo(names[0]).file_size>2_000_000_000:
                raise ValueError("Unexpected dataset. Use the original Kaggle ZIP.")
            print("Reading movie overviews. No ratings or model changes.", flush=True)
            with z.open(names[0]) as stream, io.TextIOWrapper(stream,encoding="utf-8-sig",newline="") as file:
                rows=csv.reader(file)
                header=next(rows)
                i,j=header.index("id"),header.index("overview")
                for row in rows:
                    if len(row)<=max(i,j) or row[i] not in wanted:
                        continue
                    value = " ".join(row[j].split())
                    if value.lower() not in {"","none","null","nan","no overview found."}:
                        out[row[i]]=value[:3000]
        if len(out)<70000:
            raise ValueError("Too few matches. The previous index was left alone.")
        tmp = LOCAL/"plots.new.gz"
        try:
            with gzip.open(tmp,"wt",encoding="utf-8", compresslevel=4) as f:
                json.dump(out,f,ensure_ascii=False)
            with gzip.open(tmp,"rt",encoding="utf-8") as f:
                if json.load(f)!=out:
                    raise ValueError("Could not verify plots")
            tmp.replace(PLOTS)
        finally:
            tmp.unlink(missing_ok=True)
        print(f"Verified {len(out):,} plot records. Stored locally in {PLOTS}",flush=True)
    if source is not None:
        extract(Path(source))
    elif PLOTS.is_file():
        print("Local plot index already present. No download needed.")
    else:
        with tempfile.TemporaryFile(dir=LOCAL) as f:
            print("One-time public metadata download from Kaggle (about 263 MiB).",flush=True)
            req=Request(SOURCE,headers={"User-Agent":"CineverseStudy/1.0","Accept":"application/zip"})
            with urlopen(req,timeout=90) as r:
                if not r.geturl().startswith("https://"):
                    raise ValueError("Expected HTTPS")
                while True:
                    part=r.read(1024*1024)
                    if not part:
                        break
                    if not f.tell() and part[:4]!=b"PK\x03\x04":
                        raise ValueError("Kaggle did not return a ZIP archive")
                    f.write(part)
                    if f.tell()>700*1024**2:
                        raise ValueError("Unexpected download size")
                    if f.tell()%(25*1024**2)==0: print(f"Received {f.tell()//1024**2} MiB",flush=True)
            f.seek(0)
            extract(f)
