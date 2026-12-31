import sys,re,json,random,collections
sys.path.insert(0,"scraper")
import run,readers,readers_old
raw=run.make_fetch(delay=1.2)
import requests
SHORT=re.compile("x")
A=json.load(open("docs/data.json"))["items"]; st=json.load(open("data/state.json"))["shops"]; shops={s["id"]:s for s in json.load(open("data/shops.json"))["shops"]}
by=collections.defaultdict(list)
for i in A:
    if i["status"]!="sold" and not i["price"] and not i["price_note"]: by[i["shop"]].append(i["url"])
skip={"smuk-collectables-roosendaal","brocanteurs-amsterdam","joink-eemnes","deja-vintage-den-haag"}
random.seed(5); todo=[]
for s,u in by.items():
    t=((st[s].get("detected") or shops[s]["reader"])["type"])
    if s in skip or t not in run.PRICE_ON_PAGE: continue
    todo+= [(s,t,x) for x in random.sample(u,min(12,len(u)))]
random.shuffle(todo)
c=collections.Counter()
for s,t,u in todo:
    try: h=raw(u)
    except Exception as e: c[s,type(e).__name__+" "+str(e)[:60]]+=1; continue
    f=lambda R:{k:v for k,v in R.read_detail(u,lambda _:h,strict=t!="html").items() if k in("price","price_note","available")}
    a,b=f(readers_old),f(readers); c[s,"ok"]+=1
    if len(h)<20000: print("SHORT",u,len(h),re.sub(r"\s+"," ",h)[:300])
    if a!=b or b.get("price") or b.get("available") is False: print("RES",u,a,"->",b)
for k,v in sorted(c.items()): print(k,v)
