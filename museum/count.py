import collections, csv, io, json, re, sys, time
import common as C, harvest as H
H.FULL=True; ART=H.ART_RE
src=open("museum/archive.py").read(); exec(src[src.index("FIGURE ="):src.index("who = sys.argv")].replace("H.ART_RE","ART"))
def tally(name, gen):
    st=collections.Counter(); seen=set()
    try:
        for c in gen:
            if c["id"] in seen: continue
            seen.add(c["id"]); st["looked at"]+=1
            c["cat"]=C.category(c["title"]+" "+c.get("alt",""),c["medium"])
            if not c["died"]: st["death year unknown"]+=1; continue
            if c["died"]>H.YEAR: st["in copyright"]+=1; continue
            if not fits(c): st["outside remit"]+=1; continue
            st["remit, free"]+=1; l=bool(ART.search(c["artist"])); st["remit, free, listed artist"]+=l
            q=C.quality(*c["px"],c["dims"],c["medium"])
            if not q: st["no usable size"]+=1; continue
            if max(q["w_cm"],q["h_cm"])<14: st["tiny"]+=1; continue
            if not q["ok"]: st["file too small"]+=1; continue
            st["PASS"]+=1; st["PASS "+c["cat"]]+=1; st["PASS listed artist"]+=l
    except Exception as e: st["ERROR "+repr(e)[:200]]+=1
    print("COUNT",name,json.dumps(st),flush=True)
real=H.js
def paged(url,params,key,size,skip):
    out=[]; off=0
    while True:
        d=real(url,params={**params,skip:off}); got=(d or {}).get(key,[]); out+=got; off+=size
        if len(got)<size: break
        time.sleep(.5)
    print("COUNT fetched",url,params.get("type",""),len(out),(d or {}).get("found") or (d or {}).get("info",{}).get("total"),flush=True); return out
def once(items,key):
    left=[items]
    def f(*a,**k): return {key:left.pop()} if left else {key:[]}
    return f
H.js=once([o for t in("Drawing","Print","Painting") for o in paged("https://openaccess-api.clevelandart.org/api/artworks/",{"cc0":1,"has_image":1,"type":t,"limit":1000},"data",1000,"skip")],"data"); tally("cleveland",H.cleveland())
H.js=once(paged("https://api.smk.dk/api/v1/art/search/",{"keys":"*","filters":"[public_domain:true],[has_image:true]","rows":1000},"items",1000,"offset"),"items"); tally("smk",H.smk()); H.js=real
H.ART_RE=re.compile(""); tally("nga",H.nga()); H.ART_RE=ART
r=H.S.get("https://media.githubusercontent.com/media/metmuseum/openaccess/master/MetObjects.csv",timeout=600); st=collections.Counter()
for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))):
    if x["Is Public Domain"]!="True" or x["Department"] not in ("Drawings and Prints","Asian Art","Robert Lehman Collection","European Paintings","Modern and Contemporary Art"): continue
    if not re.search(r"print|drawing|painting|lithograph|etching|woodblock|woodcut",x["Classification"]+" "+x["Object Name"],re.I): continue
    a=x["Artist Display Name"]; y=H.num((x["Artist End Date"] or "").split("|")[0].strip()[:4]); cat=C.category(x["Title"],x["Medium"]); l=bool(ART.search(a)); st["pictures"]+=1
    if not y or y>H.YEAR: st["death year unknown or in copyright"]+=1; continue
    if not fits({"cat":cat,"artist":a,"title":x["Title"]}): continue
    st["remit, free"]+=1; st["listed"]+=l
    if any(w and h and max(w,h)>=14 for w,h in H.pairs(x["Dimensions"])): st["with size 14+"]+=1; st["with size 14+ listed or nude"]+=(l or cat=="nude")
print("COUNT met",json.dumps(st),flush=True)
def tot(**p):
    d=real("https://data.rijksmuseum.nl/search/collection",params={**p,"imageAvailable":"true"}) or {}; return (d.get("partOf") or {}).get("totalItems",d.get("totalItems"))
print("COUNT rijks",{t:tot(type=t) for t in("print","drawing","painting")},"listed",{a:[tot(creator=a,type="print"),tot(creator=a,type="drawing")] for a in H.RIJKS},{w:tot(title=w) for w in("naakt","nude","badende")})
