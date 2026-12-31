import sys,re
sys.path.insert(0,"scraper")
import run,readers
from bs4 import BeautifulSoup
f=run.make_fetch(delay=2)
for n in range(3):
  for u in ["https://studio-rafe.com/products/willy-rizzo-trv-coffee-table-ice-bucket-1970/","https://studio-rafe.com/products/galotti-radice-glass-and-chrome-nesting-tables/","https://studio-rafe.com/products/jens-harald-quistgaard-stokke-coffee-table/","https://www.sitonvintage.com/product/brass-and-smoked-glass-coffee-table-by-romeo-rega-1970s/","https://studiocadmium.com/product/rare-eero-aarnio-birch-armchair-for-asko/","https://novac-vintage.nl/shop/new/earth-lounge-chair-ottoman-by-percival-lafer-for-lafer-mp-brazil-1970s/","https://www.decenniadesign.nl/product/kleurige-vintage-kapstok/","https://hetitem.com/product/schoollampen-pendels-met-glazen-kap-4-x-35-cm-1-x-40-cm/","https://www.objekt-vintage.nl/portfolio/vittorio-introini-p700-wall-unit-for-saporiti-italy-1970s/","https://www.objekt-vintage.nl/portfolio/postmodern-lounge-chair-designed-by-dirk-van-der-kooij-the-netherlands-00s/"]:
    if n and 'objekt' in u: continue
    try: h=f(u)
    except Exception as e: print("##",u,"FAIL",str(e)[:100]); continue
    t=BeautifulSoup(h,"html.parser").get_text(" ",strip=True)
    print("##",n,u,len(h))
    if len(h)<20000: print("  SHORT",re.sub(r"\s+"," ",h)[:700],"...",re.sub(r"\s+"," ",h)[-300:]); continue
    print("  prices",[t[max(0,m.start()-40):m.end()+30] for m in re.finditer("Price|Prijs|€|request|SOLD|Sold",t)][:7])
    print("  title at",[t[m.start():m.start()+500] for m in re.finditer("Rizzo TRV|Radice Glass|Stokke coffee",t)][1:2])
    print("  reader:",{k:v for k,v in readers.read_detail(u,lambda _:h,strict='objekt' in u or 'rafe' not in u).items() if k!='image'})
