"""CINEVERSE 10: original request, exclusion & review logic with a rebuilt local title index.
Keep one entry per ID and key, not one per title. No model or ratings read here.
"""
import re, unicodedata
from types import SimpleNamespace
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from cv_mood import friendly

def key(s):
    raw=unicodedata.normalize("NFKD",s.casefold())
    return re.sub(r"[\W_]+"," ","".join(c for c in raw if not unicodedata.combining(c))).strip()

def build(s,lookup092):
    entries=[]; aliases=[]
    for mid in sorted(s.titles):
        item=s.titles[mid]
        name=item['title'].strip()
        year=re.search(r"\((\d{4})\)\s*$",name)
        base=name[:year.start()].strip() if year else name
        mode,minutes=lookup092.get(mid,('unknown',None))
        entries.append((mid,name,int(year[1]) if year else None,key(base),item['genres'],mid in s.supported,mode,minutes))
        if not key(base):continue
        short=re.sub(r'\s*\([^()]*\)',' ',base).strip()
        forms=[base,friendly(base),short,friendly(short),*re.findall(r'\(([^()]+)\)',base)]
        for alias in dict.fromkeys(key(re.sub(r'^a\.k\.a\.\s*','',f,flags=re.I)) for f in forms):
            if alias:aliases.append((mid,alias))
    cat=pd.DataFrame(entries,columns=['movieId','title','title_year','title_key','genres','supported','runtime_mode','reserve_min']).set_index("movieId")
    ix=pd.DataFrame(aliases,columns=['movieId','search_key'])
    labels=pd.Series(sorted(set(ix.search_key)))
    keys=labels.to_numpy()
    link=pd.Index(keys).get_indexer(ix.search_key)
    cv=TfidfVectorizer(analyzer='char_wb',ngram_range=(2,4),lowercase=False,sublinear_tf=True,dtype=np.float32)
    XT=cv.fit_transform(keys).T.tocsr()
    def vectors(texts):
        return cv.transform(texts)
    strict=cat.runtime_mode.eq('strict')
    eligible=cat.runtime_mode.isin(['strict','estimated'])
    minutes=cat.reserve_min
    genres = cat.genres.fillna('').str.get_dummies(sep='|').astype(bool)
    genres = genres.drop(columns=['(no genres listed)'], errors='ignore')
    lookup = {g.casefold(): g for g in genres.columns}
    literal = cat.loc[cat.title_key.eq(''), 'title'].str.strip().str.casefold()
    fields = ['title', 'title_year', 'genres', 'supported', 'runtime_mode', 'reserve_min']

    def discover1004(query='', *, year=None, year_from=None, year_to=None, genres_in=(), genre_mode='all', supported_only=False, budget_min=None, buffer_min=5, allow_estimates=False, limit=10):

        def integer(v, name, low):
            if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or v < low:
                raise ValueError(f'{name} must be an integer >= {low}.')
            return int(v)
        if not isinstance(query, str) or genre_mode not in ('all', 'any'):
            raise ValueError("Use a text query and genre_mode='all' or 'any'.")
        if not all((isinstance(v, (bool, np.bool_)) for v in (supported_only, allow_estimates))):
            raise ValueError('Use True or False for support and estimates.')
        if limit is not None:
            limit = integer(limit, 'limit', 1)
        buffer_min = integer(buffer_min, 'buffer_min', 0)
        raw = query.strip()
        is_literal = raw.casefold() in literal.values
        y = re.fullmatch('(.+?)\\s*\\((\\d{4})\\)', raw)
        if not is_literal and y and y[1].strip():
            if year is not None and integer(year, 'year', 1) != int(y[2]):
                raise ValueError('The typed year and year filter disagree.')
            raw, year = (y[1].strip(), int(y[2]))
        lo = 1 if year_from is None else integer(year_from, 'year_from', 1)
        hi = 9999 if year_to is None else integer(year_to, 'year_to', 1)
        if lo > hi or (year is not None and (not lo <= integer(year, 'year', 1) <= hi)):
            raise ValueError('Conflicting year filters.')
        ok = pd.Series(True, index=cat.index)
        if year is not None:
            ok &= cat.title_year.eq(year).fillna(False)
        if year_from is not None or year_to is not None:
            ok &= cat.title_year.between(lo, hi).fillna(False)
        if supported_only:
            ok &= cat.supported
        requested = [genres_in] if isinstance(genres_in, str) else list(genres_in)
        chosen = []
        for g in requested:
            key = str(g).strip().casefold()
            if key not in lookup:
                raise ValueError(f'Unknown genre: {g}. Choose from {sorted(genres.columns)}')
            chosen.append(lookup[key])
        if chosen:
            selected = genres[sorted(set(chosen))]
            ok &= selected.all(axis=1) if genre_mode == 'all' else selected.any(axis=1)
        if budget_min is not None:
            budget_min = integer(budget_min, 'budget_min', 1)
            ok &= eligible if allow_estimates else strict
            ok &= minutes.le(budget_min - buffer_min).fillna(False)

        def result(ids, kinds, scores):
            ans = cat.loc[list(ids), fields].reset_index()
            ans['match'] = kinds
            ans['similarity'] = scores
            return ans
        if is_literal:
            ids = literal.index[literal.eq(raw.casefold())]
            return result(ids[ok.loc[ids].to_numpy(dtype=bool)][:limit], 'literal', 1.0)
        if not raw:
            rows = cat.loc[ok].reset_index().sort_values(['title_key', 'title_year', 'movieId'])
            return result(rows.movieId.head(limit), 'browse', np.nan)
        q = unicodedata.normalize('NFKD', raw.casefold())
        q = ''.join((c for c in q if not unicodedata.combining(c)))
        q = re.sub('[\\W_]+', ' ', q).strip()
        if not q:
            return result([], 'exact', np.nan)
        pos = np.flatnonzero(ok.reindex(ix.movieId).to_numpy(dtype=bool))
        ids = link[pos]
        if len(q) < 3:
            sim = (keys == q).astype(float)
            tier = np.where(keys == q, 0, 4)
        else:
            sim = (vectors([q]) @ XT).toarray().ravel()
            tier = np.select([keys == q, labels.str.startswith(q).to_numpy(), (' ' + labels + ' ').str.contains(' ' + q + ' ', regex=False).to_numpy(), sim >= 0.3], [0, 1, 2, 3], default=4)
        pos = pos[tier[ids] < 4]
        ids = link[pos]
        order = np.lexsort((pos, -sim[ids], tier[ids]))
        hits = ix.iloc[pos[order]].drop_duplicates('movieId').head(limit)
        idx = link[hits.index.to_numpy()]
        names = np.array(['exact', 'prefix', 'phrase', 'suggestion'])
        return result(hits.movieId, names[tier[idx]], sim[idx])

    def parse1005(text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Enter a movie request.')
        s = text.strip().replace('“', '"').replace('”', '"').replace('’', "'")
        quotes = re.findall('"([^"]*)"', s)
        if s.count('"') != 2 * len(quotes) or len(quotes) > 1:
            raise ValueError('Use one pair of double quotes for a title.')
        args = {}
        if quotes:
            if not quotes[0].strip():
                raise ValueError('The quoted title is empty.')
            args['query'] = quotes[0].strip()
            s = re.sub('"[^"]*"', ' ', s)
        s = ' '.join(s.casefold().split()).strip(' .?!')
        s = re.sub('^(?:please\\s+)?(?:show me|find me|find|give me|recommend|i want)(?:\\s+|$)', '', s)
        s = re.sub('^i have\\s+', 'within ', s)
        s = re.sub('\\b(?:movies?|films?)\\b', ' ', s)
        s = ' '.join(s.split())

        def take_year(m):
            if any((k in args for k in ('year', 'year_from', 'year_to'))):
                raise ValueError('Use only one release year, decade or range.')
            a, b, decade, op, yr = m.groups()
            if a:
                if int(a) > int(b):
                    raise ValueError('The year range runs backwards.')
                args.update(year_from=int(a), year_to=int(b))
            elif decade:
                args.update(year_from=int(decade), year_to=int(decade) + 9)
            elif op == 'before':
                args['year_to'] = int(yr) - 1
            elif op == 'after':
                args['year_from'] = int(yr) + 1
            else:
                args['year'] = int(yr)
            return ' '
        year_re = "\\b(?:between\\s+|from\\s+)?(\\d{4})\\s*(?:-|–|to\\b|and\\b)\\s*(\\d{4})\\b|\\b(?:(?:from|in)\\s+)?(?:the\\s+)?(\\d{3}0)'?s\\b|\\b(from|in|before|after)\\s+(\\d{4})\\b"
        s = re.sub(year_re, take_year, s)
        title_year = re.fullmatch('(.+?)\\s*\\((\\d{4})\\)', args.get('query', ''))
        if title_year:
            yr = int(title_year[2])
            if yr != args.get('year', yr) or not args.get('year_from', 1) <= yr <= args.get('year_to', 9999):
                raise ValueError('The title year conflicts with the release filter.')

        def take_time(m):
            if 'budget_min' in args:
                raise ValueError('Use only one time limit.')
            op, h, extra, mins = m.groups()
            hours = {'one': 1, 'two': 2, 'three': 3, 'four': 4}
            h = hours[h] if h in hours else int(h or 0)
            total = 60 * h + int(extra or mins or 0)
            if extra and int(extra) >= 60:
                raise ValueError('Use fewer than 60 minutes after hours.')
            cap = total - int(op in ('under', 'less than'))
            if cap < 1:
                raise ValueError('The time limit is too short.')
            args.update(budget_min=cap, buffer_min=5 if op == 'within' else 0)
            return ' '
        time_re = '\\b(under|less than|at most|within)\\s+(?:(one|two|three|four|\\d+)\\s*(?:hours?|hrs?|h)\\b(?:\\s*(?:and\\s+)?(\\d+)\\s*(?:minutes?|mins?|m)\\b)?|(\\d+)\\s*(?:minutes?|mins?|m)\\b)'
        s = re.sub(time_re, take_time, s)
        for phrase, key in [('supported only', 'supported_only'), ('allow estimates', 'allow_estimates')]:
            s, n = re.subn('\\b' + phrase + '\\b', ' ', s)
            if n:
                args[key] = True
        genres = 'Action Adventure Animation Children Comedy Crime Documentary Drama Fantasy Film-Noir Horror IMAX Musical Mystery Romance Sci-Fi Thriller War Western'.split()
        names = {g.casefold(): g for g in genres}
        names.update({'sci fi': 'Sci-Fi', 'scifi': 'Sci-Fi', 'science fiction': 'Sci-Fi', 'film noir': 'Film-Noir', 'animated': 'Animation', 'romantic': 'Romance', 'comedies': 'Comedy', 'thrillers': 'Thriller'})
        s = ' '.join(s.replace(',', ' ').split())
        s = re.sub('^(?:a|an|some|either)\\s+', '', s)
        pattern = '\\b(?:' + '|'.join(map(re.escape, sorted(names, key=len, reverse=True))) + ')\\b'
        found = re.findall(pattern, s)
        rest = ' '.join(re.sub(pattern, ' # ', s).split())
        if found:
            if not re.fullmatch('#(?:\\s+(?:(?:and|or)\\s+)?#)*', rest):
                raise ValueError('Unrecognized wording. Quote titles and use explicit genre names.')
            if 'or' in rest and ('and' in rest or '# #' in rest):
                raise ValueError('Choose either AND or OR, not a mixture.')
            args['genres_in'] = list(dict.fromkeys((names[g] for g in found)))
            args['genre_mode'] = 'any' if 'or' in rest else 'all'
        elif rest:
            raise ValueError(f'Unrecognized text: {rest!r}. Put movie titles in double quotes.')
        if not args or set(args) == {'allow_estimates'}:
            raise ValueError('Specify a title, genre, release period or time limit.')
        return args

    def review1006(text, *, limit=10, suggestions=False):
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Enter a nonempty movie request.')
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError('Use a positive integer limit or None.')
        if type(suggestions) is not bool:
            raise ValueError('Use True or False for suggestions.')
        s = text.strip().replace('“', '"').replace('”', '"').rstrip(' .?!')
        if s.count('"') not in (0, 2):
            raise ValueError('Quote at most one title using two double quotes.')
        masked = re.sub('"[^"]*"', lambda m: ' ' * len(m[0]), s)
        markers = list(re.finditer('\\b(?:without|excluding|but not|but no)\\b', masked, re.I))
        if len(markers) > 1:
            raise ValueError('Use one trailing exclusion list, e.g. without Horror or War.')
        blocked = []
        if markers:
            mark = markers[0]
            tail = s[mark.end():].strip()
            s = s[:mark.start()].rstrip(' ,')
            if not tail or '"' in tail:
                raise ValueError('Put excluded genres at the end, after the title and filters.')
            if re.search('\\band\\b', tail, re.I):
                raise ValueError("For separate exclusions, use 'without Horror or War'.")
            for item in re.split('\\s*,\\s*|\\s+or\\s+', tail, flags=re.I):
                if not item.strip():
                    raise ValueError('Missing excluded genre.')
                part = parse1005(item)
                if set(part) != {'genres_in', 'genre_mode'} or len(part['genres_in']) != 1:
                    raise ValueError('Use one genre per exclusion, separated by commas or OR.')
                blocked.append(part['genres_in'][0])
            blocked = sorted(set(blocked))
        args = parse1005(s)
        conflict = set(args.get('genres_in', [])) & set(blocked)
        if conflict:
            raise ValueError('Both included and excluded: ' + ', '.join(sorted(conflict)))
        pool = discover1004(**args, limit=None)
        n_before = len(pool)
        unknown = removed = 0
        if blocked:
            g = pool.genres.fillna('').str.strip()
            known = ~g.isin(['', '(no genres listed)'])
            allowed = g.str.split('|', regex=False).map(set(blocked).isdisjoint)
            unknown = int((~known).sum())
            removed = int((known & ~allowed).sum())
            pool = pool.loc[known & allowed].copy()
        exact_n = 0
        if 'query' in args:
            exact = pool['match'].isin(['exact', 'literal'])
            exact_n = int(exact.sum())
            if exact_n:
                pool = pool.loc[exact]
                status = 'exact' if exact_n == 1 else 'choose_title'
            elif len(pool):
                status = 'suggestions' if suggestions else 'suggestions_available'
                if not suggestions:
                    pool = pool.iloc[:0]
            else:
                status = 'no_match'
        else:
            status = 'browse' if len(pool) else 'no_match'
        return dict(status=status, filters=args, excluded=blocked, candidates=n_before, unknown_genres=unknown, removed=removed, exact=exact_n, results=pool.head(limit).reset_index(drop=True))

    def ask1006(text, *, limit=10, suggestions=False):
        return review1006(text, limit=limit, suggestions=suggestions)['results']
    return SimpleNamespace(discover=discover1004, parse=parse1005, review=review1006, ask=ask1006)
