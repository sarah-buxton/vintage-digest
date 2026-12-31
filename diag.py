import sys,re
sys.path.insert(0,"scraper")
import run
from bs4 import BeautifulSoup
f=run.make_fetch(delay=2)
for u in ["https://studio-rafe.com/products/willy-rizzo-trv-coffee-table-ice-bucket-1970/","https://www.ritter-studio.com/produit/pair-of-italian-diabolo-lamps/","https://winkelbijdetijd.nl/product/woonstijlen/hollywood-regency/vintage-pauw-illustratie/","https://hetitem.com/product/wandmeubel-niklas-rutger-andersson-ikea-modulair-80s/"]:
    h=f(u); print("##",u,len(h)); print(h[:1500])
    print("TEXT",BeautifulSoup(h,"html.parser").get_text(" ",strip=True)[-900:])
import json
A=json.load(open("docs/data.json"))["items"]
for i in A:
    if i["shop"]=="objekt-asperen" and i["status"]!="sold" and not i["price"]:
        t=BeautifulSoup(f(i["url"]),"html.parser").get_text(" ",strip=True)
        print("OBJ",i["url"],[t[max(0,m.start()-20):m.end()+45] for m in re.finditer("Price|Prijs|euro|€",t)][:4])
