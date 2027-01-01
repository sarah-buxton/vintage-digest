import requests,re,json,concurrent.futures as c
UA={"User-Agent":"Mozilla/5.0 (personal daily design digest; one visit per day)","Accept-Language":"nl,en;q=0.8"}
S="""www.naintrading.nl www.rugvista.nl www.vintagecarpets.com houseify.com bababoho.com kelim.nl www.vintageperzen.nl www.morgenland-tapijten.nl www.morgenlandteppiche.de www.trendcarpet.nl www.carpetsandrugs.nl www.koreman.nl www.rozenkelim.nl www.edelgrund.com www.sukhi.nl www.davoud.nl www.nowrozy.nl www.theweaveryshop.com www.thesouks.nl www.perzischtapijt.nl www.tapijtenloods.nl www.oldyarn.nl www.kilimshop.nl www.vloerkledenloods.nl www.carpetcenter.nl www.rugsville.co.uk www.orientcarpets.nl www.iranischtapijt.nl www.teppichprinz.de www.floorstory.co.uk www.carpet-art.nl www.lilla.nl www.antiquerugs.eu www.knots.rugs www.wovenground.com www.therugseller.co.uk www.landryandarcari.com www.carpetu2.com www.little-persia.com www.frithrugs.co.uk www.londonhouserugs.co.uk www.olddutchrugs.nl www.benirugs.com www.kelimrugs.nl www.desertrugs.nl www.zigler.nl www.mooirugs.nl www.mahalrugs.com www.orientteppich-online.de www.global-carpet.de www.teppich-michel.de www.carpetsatisfy.nl www.jaipurrugs.com www.ruggallery.eu www.tapis-chic-collection.fr www.allcarpets.de www.teppichcenter24.de www.rugs-store.eu www.nazmiyalantiquerugs.com www.persiskatepper.no www.benadum.de www.kelimwinkel.nl www.tapijtgallerij.nl""".split()
def g(u):
    try:
        r=requests.get(u,headers=UA,timeout=25); return r
    except Exception as e: return type(e).__name__
def go(h):
    b="https://"+h; r=g(b+"/")
    if isinstance(r,str): return f"{h}: {r}"
    o=f"{h}: {r.status_code} -> {r.url} {re.sub(chr(10),' ',(re.search('<title[^>]*>(.*?)</title>',r.text,re.S) or [0,''])[1]).strip()[:80]}"
    if r.status_code!=200: return o
    root="/".join(r.url.split("/")[:3])
    p=g(root+"/products.json?limit=2")
    if not isinstance(p,str) and p.status_code==200 and '"products"' in p.text[:30]: o+=" | SHOPIFY"
    w=g(root+"/wp-json/wc/store/v1/products?per_page=1")
    if not isinstance(w,str) and w.status_code==200 and w.headers.get("X-WP-Total"): o+=" | WOO "+w.headers["X-WP-Total"]
    rb=g(root+"/robots.txt")
    if not isinstance(rb,str): o+=" | robots "+str(rb.status_code)+" "+" ; ".join(l for l in rb.text.splitlines() if re.search("sitemap|^user-agent: \*",l,re.I))[:200]
    return o
with c.ThreadPoolExecutor(12) as x:
    for o in x.map(go,S): print(o,flush=True)
