import json,re,sys,time
sys.path.insert(0,'scraper')
import requests
from bs4 import BeautifulSoup
import run,readers
f=run.make_fetch()
refused=set()
for shop,url in json.load(open('diag/urls.json')):
    print('\n@@',shop,url)
    if shop in refused: print('skipped: site refused'); continue
    try: h=f(url)
    except Exception as e:
        print('ERR',str(e)[:200])
        if readers.http_status(e) in (403,429): refused.add(shop)
        continue
    try: print('READ',{k:str(v)[:110] for k,v in readers.read_detail(url,lambda u:h).items()})
    except Exception as e: print('READERR',repr(e))
    s=BeautifulSoup(h,'html.parser')
    for t in s.find_all('script',type='application/ld+json'):
        for m in re.finditer(r'"offers?".{0,250}',t.string or '',re.I|re.S): print('LD',re.sub(r'\s+',' ',m.group(0)))
    for t in s.find_all('meta'):
        if re.search('price|avail',str(t.get('property') or t.get('name')),re.I): print('META',t)
    for t in s(['script','style']): t.extract()
    x=re.sub(r'\s+',' ',s.get_text(' '))
    n=0
    for m in re.finditer(r'€|£|\bEUR|\bprice|\bprijs|\bprix|sold\b|verkocht|op aanvraag|on request|sur demande',x,re.I):
        n+=1
        if n>9: break
        print('TX',x[max(0,m.start()-50):m.end()+70])
    h1=s.find('h1'); print('BODY',readers._piece_text(BeautifulSoup(str(s),'html.parser'),None)[:350])
    if shop in('7th-sense-furniture-essen','room-light-design'):
        print('LINKS',sorted({a['href'] for a in s.find_all('a',href=True)})[:60])
for u in ('https://patinaberlin.de/products.json?limit=250&page=1','https://patinaberlin.de/products.json?limit=250&page=2'):
    p=json.loads(f(u))['products'] ; print('@@ patina feed',len(p),sum(any(v.get('available') for v in q['variants']) for q in p))
p=json.loads(f('https://www.indubio.nl/products.json?limit=5'))['products']
for q in p: print('@@ indubio',q['title'],[ (v['price'],v.get('available')) for v in q['variants']],q.get('tags'),re.sub('<[^>]+>',' ',q['body_html'] or '')[:400])
