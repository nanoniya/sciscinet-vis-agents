"""Idempotent public OpenAlex requests. No keys or contact information."""
import os
for key in "OPENROUTER_API_KEY ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL OPENAI_API_KEY".split():
    os.environ.pop(key, None)
from pathlib import Path
import hashlib, gzip, json, time, httpx, threading
from concurrent.futures import ThreadPoolExecutor
here = Path(__file__).resolve().parent
cache = here/'cache'
cache.mkdir(exist_ok=True)
client=httpx.Client(timeout=90,trust_env=False)
lock=threading.Lock()
columns='id,title,publication_year,cited_by_count,primary_topic,authorships,referenced_works'
def page(f, select=columns, **kw):
    params=dict(filter=f,per_page=200,**kw)
    if select: params['select']=select
    name=cache/(hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()+'.gz')
    if not name.exists():
        for i in range(6):
            try:
                r=client.get('https://api.openalex.org/works',params=params)
                if r.status_code==429 or int(r.headers.get('x-ratelimit-remaining',1000)) < 25:
                    raise RuntimeError('Public quota low. Resume after reset.')
                if r.status_code in (400,401,403): raise ValueError(r.text[:600])
                r.raise_for_status()
                js=r.json()
                with lock:
                    print(name.stem[:7],len(js.get('results',js.get('group_by',[]))),js['meta']['count'],'remaining',r.headers.get('x-ratelimit-remaining'),flush=True)
                    tmp=name.with_suffix('.tmp')
                    tmp.write_bytes(gzip.compress(r.content,compresslevel=3))
                    tmp.replace(name)
                return js
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                print(str(exc)[:120],flush=True)
                if i==5:raise
                time.sleep(3+i*4)
    return json.loads(gzip.decompress(name.read_bytes()))
def parallel(fn,items):
    with ThreadPoolExecutor(3) as pool: return list(pool.map(fn,items))
def sample(f,n,seed=231):
    return sum(parallel(lambda p:page(f,sample=n,seed=seed,page=p)['results'],range(1,(n+199)//200+1)),[])
fsu='institutions.id:I103163165'
cs='primary_topic.field.id:17'
SOURCES = {
    'FSU': (fsu,120),
    'Computing': (cs,120),
    'Life': ('primary_topic.domain.id:1',120),
    'Social': ('primary_topic.domain.id:2',120),
    'Physical': ('primary_topic.domain.id:3',120),
    'Health': ('primary_topic.domain.id:4',120),
}

def candidates():
    filt='publication_year:2000-2018,referenced_works_count:8-35,type:article,authors_count:1-30,'
    return {label:sample(filt+query,400) for label,(query,_) in SOURCES.items()}

def short(s): return s.rsplit('/',1)[-1]

def pool():
    seen=set()
    for label,items in candidates().items():
        eligible=[]
        for w in items:
            if (w['id'] not in seen and w['title'] and w.get('primary_topic')
                    and 1<=len(w['authorships'])<=30
                    and 8<=len(set(w['referenced_works']))<=35
                    and w['id'] not in w['referenced_works']):
                seen.add(w['id'])
                eligible.append(w)
        yield label,sorted(eligible,key=lambda w:w['id'])

def focal():
    # No sorting by citations, CD, team size or the direction of the association.
    import random
    rng=random.Random(231)
    out=[]
    for label,items in pool():
        rng.shuffle(items)
        for w in items[:SOURCES[label][1]]:
            out.append(dict(w,frame=label))
    if len(out)!=720: raise ValueError('Cohort changed, review strata')
    return sorted(out,key=lambda w:(w['publication_year'],w['id']))

def annual_union(w):
    """One count per distinct later work citing the focal work or ANY listed reference."""
    first=w['publication_year']+1
    ids=sorted(set(short(r) for r in [w['id'],*w['referenced_works']]))
    filt=f'publication_year:{first}-2025,cites:'+'|'.join(ids)
    blob=page(filt,None,group_by='publication_year')
    result={int(r['key']):int(r['count']) for r in blob['group_by']}
    if sum(result.values())!=blob['meta']['count'] or any(not first<=y<=2025 for y in result):
        raise ValueError(f"Inconsistent grouped count for {w['id']}")
    return result

def groups(ws):
    # Ensure each request has a manageable number of pages.
    batch=[]
    for w in ws:
        if batch and (len(batch)>=95 or sum(v['cited_by_count'] for v in batch)+w['cited_by_count']>7500):
            yield batch
            batch=[]
        batch.append(w)
    if batch: yield batch

def neighborhoods(ws):
    ids=sorted(short(w['id']) for w in ws)
    start=min(w['publication_year'] for w in ws)+1
    filt='publication_year:'+str(start)+'-2025,cites:'+'|'.join(ids)
    rows={}
    params={'page':1}
    expected=None
    while params['page']<=50:
        js=page(filt,'id,publication_year,referenced_works',**params)
        if expected is None: expected=js['meta']['count']
        for obj in js['results']:
            rows[obj['id']]=obj
        if len(rows)==expected or not js['results']: break
        params['page']+=1
    if len(rows)!=expected: raise RuntimeError('Incomplete direct-citation pagination')
    return rows

def corpus(ws):
    scope='publication_year:1995-2025,authors_count:1-30,type:article'
    rows={w['id']:w for w in ws}
    def add(items,n):
        goal=len(rows)+n
        for w in items:
            if w['primary_topic'] and w['title'] and len(w['authorships'])<=30:
                rows[w['id']]=w
            if len(rows)>=goal:break
    add(sample(scope+','+fsu,1000),800)
    add(sample(scope+','+cs,500),300)
    seeds=[]
    for tag in ('visualization','bibliometric'):
        items=page(scope+',title.search:'+tag)['results']
        add(items,170)
        seeds.extend(short(w['id']) for w in items[:35])
    for block in (seeds[:35],seeds[35:]):
        add(sample(scope+',cites:'+'|'.join(block),600),380)
    if len(rows)<3000:
        add(sample(scope+','+fsu,800,421),3000-len(rows))
    return list(rows.values())
