import json,re,sys,random,collections,requests
from bs4 import BeautifulSoup
random.seed(5)
d=json.load(open('docs/data.json'));H={"User-Agent":"Mozilla/5.0 (personal weekly vintage digest; one visit per week)"}
def get(u,**k): return requests.get(u,headers=H,timeout=25,**k)
print("== van ons")
v=[i for i in d['items'] if i['shop']=='van-ons-nederhemert' and i['status']=='live'][:2]
for i in v:
    for u in (i['image'],i['image'].split('?')[0]):
        try: r=get(u);print(r.status_code,r.headers.get('content-type'),len(r.content),r.url[:120])
        except Exception as e: print('ERR',str(e)[:150])
    h=get(i['url']).text;s=BeautifulSoup(h,'html.parser')
    print([ (m.get('property'),m.get('content')) for m in s.find_all('meta') if 'image' in str(m.get('property'))][:3])
    print([str(x)[:260] for x in s.find_all('img')[:5]])
miss=collections.defaultdict(list)
for i in d['items']:
    if i['status']=='live' and i['price'] is None and not i['price_note']: miss[i['shop']].append(i)
for s,l in sorted(miss.items(),key=lambda x:-len(x[1])):
    if len(l)<9: continue
    print('\n==',s,len(l))
    for i in random.sample(l,3):
        try: h=get(i['url'])
        except Exception as e: print('ERR',str(e)[:100]);continue
        soup=BeautifulSoup(h.text,'html.parser')
        ld=re.findall(r'"(?:price|lowPrice)"\s*:\s*"?([\d.,]+)',h.text)[:4]
        om=soup.find('meta',attrs={'property':'product:price:amount'})
        for t in soup(['script','style']): t.extract()
        t=(soup.find('main') or soup.body or soup).get_text(' ',strip=True)
        c=[t[max(0,m.start()-35):m.end()+30] for m in re.finditer(r'€|\bEUR|\beuro\b|prijs|\bprice|on request|aanvraag|\bsold\b|verkocht',t,re.I)][:5]
        print(h.status_code,i['url'][:110],'| ld',ld,'| meta',om and om.get('content'),'|',c)
