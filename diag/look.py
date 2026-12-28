import re,requests,time
from bs4 import BeautifulSoup
U="https://www.roomlightdesign.com/shop"
for name,u,h in (('plain',U,{}),('de',U,{'Accept-Language':'de-DE,de;q=0.9'}),('nl',U,{'Accept-Language':'nl-NL,nl;q=0.9'}),('last',U+'?page=11',{}),('past',U+'?page=12',{})):
    r=requests.get(u,headers={'User-Agent':'Mozilla/5.0 (personal weekly vintage digest; one visit per week)',**h},timeout=30); s=BeautifulSoup(r.text,'html.parser')
    print('@@',name,r.status_code,[x.get_text(strip=True) for x in s.select('.price')][:4],len(s.select('.listing-card')),re.findall(r'locale_currency_code":"(\w+)',r.text)[:2]); time.sleep(1)
r=requests.get('https://www.howaboutout.com/shop',headers={'User-Agent':'Mozilla/5.0'},timeout=30); print('@@how',sorted(set(re.findall(r'href="(/shop[^"]*)"',r.text)))[:40])
