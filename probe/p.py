import requests,re,json,time,gzip
UA={"User-Agent":"Mozilla/5.0 (personal daily design digest; one visit per day)","Accept-Language":"nl,en;q=0.8"}
def g(u):
    time.sleep(.7)
    try:
        r=requests.get(u,headers=UA,timeout=60); return r
    except Exception as e: print("ERR",u,type(e).__name__)
def txt(r):
    c=r.content
    return gzip.decompress(c).decode("utf8","replace") if c[:2]==b"\x1f\x8b" else r.text
def walk(u,depth=0,cap=60):
    out=[];q=[u];n=0
    while q and n<cap:
        x=q.pop(0); r=g(x); n+=1
        if r is None or r.status_code!=200: print("  bad",x,r and r.status_code); continue
        t=txt(r); l=[a.replace("&amp;","&").strip() for a in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>",t)]
        if "<sitemapindex" in t[:3000]: 
            print("  index",x,len(l),l[:25]); q+=l
        else: out+=l
    return out
P=re.compile(r"(\d{2,3})(?:[.,-]\d)?(?:-?cm)?[-_ ]?x[-_ ]?(\d{2,3})",re.I)
def near(a,b,t): return any(abs(x-281)<=t and abs(y-306)<=t for x,y in((a,b),(b,a)))
for s in ["https://www.naintrading.nl/sitemap.xml","https://www.rugvista.nl/sitemap.xml","https://www.vintagecarpets.com/sitemap_nl.xml","https://rozenkelim.nl/sitemap.xml","https://carpetu2.com/sitemap-com.xml","https://teppichprinz.de/sitemap.xml","https://www.teppich-michel.de/share/sitemap.xml","https://www.trendcarpet.nl/sitemap.xml.gz","https://www.londonhouserugs.co.uk/sitemap.xml","https://www.tapijtenloods.nl/sitemap.xml","https://www.teppichcenter24.de/sitemap.xml"]:
    print("=====",s); u=walk(s); sz=[(x,tuple(map(int,P.search(x.split('/')[-1]).groups()))) for x in u if P.search(x.split('/')[-1])]
    print("  urls",len(u),"with size",len(sz),"±1:",sum(near(*z,1) for _,z in sz),"±5:",sum(near(*z,5) for _,z in sz))
    print("  sample",u[len(u)//2:len(u)//2+3]); print("  match",[x for x,z in sz if near(*z,2)][:8])
