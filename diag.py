import requests,time
B="https://nuvintage.nl/wp-json/"
s=requests.Session();s.headers["User-Agent"]="Mozilla/5.0 (personal weekly vintage digest; one visit per week)"
for q in ["wc/store/v1/products?per_page=1","wc/store/v1/products?per_page=10&page=1&orderby=date&order=desc","wc/store/v1/products?per_page=25&page=1&orderby=date&order=desc","wc/store/v1/products?per_page=50&page=1&orderby=date&order=desc","wc/store/v1/products?per_page=100&page=1&orderby=date&order=desc","wc/store/v1/products?per_page=100&page=2&orderby=date&order=desc","wp/v2/product?per_page=5"]:
    t=time.time()
    try:
        r=s.get(B+q,timeout=60)
        try:
            j=r.json();n=len(j);x=[(p.get("id"),p.get("name") or p.get("title")) for p in j[:2]] if isinstance(j,list) else j
        except Exception: n,x=None,r.text[:200]
        print("DIAG",q,r.status_code,r.headers.get("x-wp-total"),n,f"{time.time()-t:.1f}s",str(x)[:300])
        if r.status_code in(403,429): break
    except Exception as e: print("DIAG",q,repr(e)[:200])
    time.sleep(3)
