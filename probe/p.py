import requests,re,json,time
UA={"User-Agent":"Mozilla/5.0 (personal daily design digest; one visit per day)","Accept-Language":"nl,en;q=0.8"}
def g(u):
    time.sleep(1)
    try: return requests.get(u,headers=UA,timeout=40)
    except Exception as e: print("ERR",u,type(e).__name__)
for h in ["www.naintrading.nl","www.rugvista.nl","www.vintagecarpets.com","houseify.com","kelim.nl","nowrozy.nl","www.vintageperzen.nl","rozenkelim.nl","www.little-persia.com","rugu2.com","teppichprinz.de","www.teppich-michel.de","www.trendcarpet.nl","www.ochreandred.nl"]:
    r=g(f"https://{h}/robots.txt")
    if r is None: continue
    print("=====",h,r.status_code)
    keep=False
    for l in r.text.splitlines():
        if l.lower().startswith("user-agent"): keep="*" in l
        elif keep and l.strip() and not l.startswith("#"): print("  ",l[:110])
for u in ["https://www.naintrading.nl/oosterse-tapijten/?length=306&width=281","https://www.rugvista.nl/c/vloerkleden?width=280-282&length=305-307","https://www.vintagecarpets.com/nl/vintage-tapijten","https://houseify.com/vloerkleden/"]:
    r=g(u)
    if r is None: continue
    t=r.text
    print("#####",u,r.status_code,r.url,len(t))
    b=re.sub(r"<(script|style|svg)[^>]*>.*?</\1>","",t,flags=re.S)
    i=[m.start() for m in re.finditer(r"\d{3}\s?[xX×]\s?\d{3}",b)]
    for k in i[2:4]: print(re.sub(r"\s+"," ",b[max(0,k-900):k+900]),"\n---")
