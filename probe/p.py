import requests,re,json,time,html
UA={"User-Agent":"Mozilla/5.0 (personal daily design digest; one visit per day)","Accept-Language":"nl,en;q=0.8"}
def g(u):
    time.sleep(.8)
    try: return requests.get(u,headers=UA,timeout=60)
    except Exception as e: print("ERR",u,type(e).__name__)
N=r"(\d{2,3})(?:[.,]\d+)?"
P=re.compile(r"(?<!\d)"+N+r"\s*(?:cm)?\s*[x×✕*]\s*"+N+r"(?!\d)",re.I)
def near(a,b,t): return any(abs(x-281)<=t and abs(y-306)<=t for x,y in((a,b),(b,a)))
def rep(h,ps):
    c=0;hit=[]
    for t,u,d in ps:
        z=[tuple(map(int,m)) for m in P.findall(t)] or [tuple(map(int,m)) for m in P.findall(d)]
        c+=bool(z)
        if any(near(*q,5) for q in z): hit.append((t[:90],u))
    print("=====",h,"products",len(ps),"with size",c,"±5:",hit[:10]); print("   ex",[p[0][:80] for p in ps[:4]], "| desc", ps[0][2][:500] if ps else "")
for b in ["https://bababoho.com","https://kelim.nl","https://vloerkledenloods.nl"]:
    ps=[]
    for p in range(1,30):
        r=g(f"{b}/products.json?limit=250&page={p}&country=NL")
        if r is None or r.status_code!=200: print(b,r and r.status_code);break
        l=r.json()["products"]
        ps+=[(x["title"]+" "+" ".join(v["title"] for v in x["variants"]),x["handle"],re.sub("<[^>]+>"," ",html.unescape(x.get("body_html") or ""))) for x in l]
        if len(l)<250: break
    rep(b,ps)
for b in ["https://houseify.com","https://www.vintageperzen.nl","https://edelgrund.com","https://nowrozy.nl","https://www.thesouks.nl"]:
    ps=[]
    for p in range(1,40):
        r=g(f"{b}/wp-json/wc/store/v1/products?per_page=100&page={p}")
        if r is None or r.status_code!=200: print(b,r and r.status_code);break
        l=r.json()
        ps+=[(x["name"],x["permalink"]," ".join(a["name"]+": "+",".join(t["name"] for t in a["terms"]) for a in x["attributes"])+" "+re.sub("<[^>]+>"," ",html.unescape(x["short_description"]+x["description"]))) for x in l]
        if len(l)<100: break
    rep(b,ps)
for u in ["https://www.naintrading.nl/oosterse-tapijten/berbers-ela-design-306x279-p-214744","https://www.vintagecarpets.com/nl/kelim-281x253-26600","https://rozenkelim.nl/beni-mguild-278cm-x-165cm","https://teppichprinz.de/Caucasian/65425"]:
    r=g(u); 
    if r is None: continue
    t=r.text; print("#####",u,r.status_code,len(t)); print("  LD",[re.sub(r"\s+"," ",x)[:1200] for x in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>',t,re.S)][:5])
    print("  OG",re.findall(r'<meta[^>]*(?:og:image|og:title|price)[^>]*>',t)[:6])
    b=re.sub(r"\s+"," ",re.sub("<[^>]+>"," ",re.sub(r"<(script|style|svg)[^>]*>.*?</\1>","",t,flags=re.S)))
    for m in list(re.finditer(r"verzend|versand|shipping|uitverkocht|verkocht|op voorraad",b,re.I))[:8]: print("   ~",b[max(0,m.start()-60):m.start()+110])
