import re,run
f=run.make_fetch()
from bs4 import BeautifulSoup
import readers
for u in ['https://www.puttenaers.com/catalog/furniture/pair-of-sculptural-high-back-lounge-chairs-Pdypzb','https://www.puttenaers.com/catalog/furniture/set-of-6-italian-folding-chairs-1970s-DbDwAa']:
    t=f(u); print('PAGE',u,readers.read_detail(u,lambda x:t))
    s=BeautifulSoup(t,'html.parser')
    for x in s.find_all('script',type='application/ld+json'): print('LD',(x.string or '')[:1500])
    for x in s.find_all('meta'): 
        if 'price' in str(x): print(x)
    h=s.find('h1'); b=readers._piece_text(s,h); print('BODY',b[:1800]); print([b[max(0,m.start()-60):m.end()+30] for m in re.finditer('€|euro|request|sold',b,re.I)][:12])
