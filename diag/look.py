import json,re,sys
sys.path.insert(0,'scraper')
from bs4 import BeautifulSoup
import run,readers
f=run.make_fetch()
st=json.load(open('data/state.json'))
def L(s): return [v for v in st['items'].values() if v['shop']==s and v['status']=='live']
def get(u):
    try: return f(u)
    except Exception as e: print('ERR',u,str(e)[:150])
def txt(h):
    s=BeautifulSoup(h,'html.parser')
    for t in s(['script','style']): t.extract()
    return re.sub(r'\s+',' ',s.get_text(' '))
for u in ['https://www.roomlightdesign.com/shop']+['https://www.roomlightdesign.com/shop?page=2']:
    h=get(u)
    if not h: continue
    s=BeautifulSoup(h,'html.parser'); a=s.find_all('a',href=re.compile('/listing/'))
    print('@@room',u,len(h),len({x['href'] for x in a}))
    if a: print(str(a[0].parent)[:1500])
    print('PAGES',sorted({x['href'] for x in s.find_all('a',href=re.compile('page'))})[:20])
    print('CUR',[h[max(0,m.start()-80):m.end()+80] for m in re.finditer('currency',h,re.I)][:8])
    first=first if u.endswith('2') else ['https:'+x['href'] for x in a[:3]]
for u in first:
    h=get(u) or ''; print('@@listing',u,len(h)); print([re.sub(r'\s+',' ',h[max(0,m.start()-100):m.end()+160]) for m in re.finditer(r'price|\$\d|EUR',h)][:14]); print(readers.read_detail(u,lambda x:h) if h else '')
for v in L('gagarin-stuttgart'):
    if v.get('price'): continue
    h=get(v['url'])
    if h: s=BeautifulSoup(h,'html.parser'); print('@@gag',v['url'],re.sub(r'\s+',' ',(s.select_one('.qodef-portfolio-single-holder') or s).get_text(' ')).split('Related Posts')[0][-260:])
for sid in ('veenbrink-design-den-bosch',):
    for v in L(sid):
        h=get(v['url'])
        if h: i=h.find('<h1'); print('@@vee',v['url'],v.get('price'),re.sub(r'\s+',' ',h[max(0,i-350):i+500]))
for sid in ('pled-maarheeze','redesignable-bergen-op-zoom','smuk-collectables-roosendaal','studio-1-nes-aan-de-amstel'):
    for v in L(sid):
        if v.get('price'): continue
        h=get(v['url'])
        if h:
            t=txt(h); print('@@',sid,v['url'],[t[max(0,m.start()-40):m.end()+25] for m in re.finditer(r'\bsold\b|\bverkocht\b|reserv',t,re.I)][:6], re.findall(r'.{60}price.{60}',h)[:4] if sid[:8]=='studio-1' else '')
for u in ('https://www.vintagehaarlem.nl/product/hans-hartl-boomerang-bureau/','https://www.vintagehaarlem.nl/product/brutalist-wandlamp/'):
    h=get(u)
    if h: print('@@haarlem',txt(h)[:1500]); print(re.findall(r'<body[^>]*>|class="product[^"]*"',h)[:3])
h=get('https://www.vintagehaarlem.nl/wp-json/wc/store/v1/products?per_page=100&orderby=date&order=desc')
for p in json.loads(h or '[]')[:60]: print('@@hw',p['name'][:40],p['is_in_stock'],p['prices']['price'],[c['name'] for c in p['categories']],p['permalink'][-60:],re.sub('<[^>]+>',' ',(p['short_description']+p['description']))[-60:].replace('\n',' '))
at=L('atkris-haaften'); 
h=get(at[0]['url'])
if h:
    for m in list(re.finditer(r'€',h))[-4:]: print('@@atk',re.sub(r'\s+',' ',h[max(0,m.start()-500):m.end()+200]))
h=get('https://www.atkris.com/collectie') or ''
s=BeautifulSoup(h,'html.parser')
for a in s.find_all('a',href=re.compile('/items/'))[:200:20]: print('@@atkcard',a['href'],re.sub(r'\s+',' ',a.parent.get_text(' '))[:200])
