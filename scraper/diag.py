import json,random,collections,re,sys
import run, readers, old_readers
fetch=run.make_fetch()
st=json.load(open('data/state.json')); shops={s['id']:s for s in json.load(open('data/shops.json'))['shops']}
for u in ['https://betonbrut.co.uk/wp-json/wp/v2/categories?per_page=100','https://www.retrorevolution.nl/products/394-claus-bolby-veega-acrylic-art-wall-light-1968.html','https://www.puttenaers.com/catalog/furniture/pair-of-sculptural-high-back-lounge-chairs-Pdypzb','https://www.puttenaers.com/catalog/furniture/set-of-6-italian-folding-chairs-1970s-DbDwAa']:
    try:
        t=fetch(u); print('PAGE',u,len(t),repr(t[:200]))
        for m in list(re.finditer(r'€|price|prijs',t,re.I))[:25]: print('   ',repr(t[max(0,m.start()-60):m.end()+80]))
    except Exception as e: print('FAIL',u,str(e)[:200])
by=collections.defaultdict(list)
for v in st['items'].values():
    s=shops.get(v['shop']); 
    if s and v['status']=='live' and v.get('price'):
        t=(st['shops'][v['shop']].get('detected') or s.get('reader') or {}).get('type')
        if t=='html': by[v['shop']].append(v)
rng=random.Random(1); n=0
for sid,its in by.items():
    pick=rng.sample(its,min(4,len(its)))+[v for v in its if run.implausible(v['price'],v['title'])][:4]
    for v in pick:
        try: t=fetch(v['url'])
        except Exception as e: print(sid,'fail',str(e)[:80]); break
        a=old_readers.read_detail(v['url'],lambda u:t).get('price'); b=readers.read_detail(v['url'],lambda u:t).get('price'); n+=1
        if a!=b: print('DIFF',sid,v['url'],'stored',v['price'],'old',a,'new',b)
        elif run.implausible(v['price'],v['title']): print('same',sid,v['url'],v['price'],b)
print('compared',n,'pages in',len(by),'shops')
