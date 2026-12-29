import requests
for no in "RP-P-1946-42 RP-P-1951-885 RP-P-1946-120 RP-T-00-2715 RP-P-1926-560 RP-T-2010-43-972-3 RP-P-2010-221-484 RP-T-1994-148 RP-P-1935-870 RP-P-1968-288 RP-P-1961-152 RP-P-1948-474".split():
    s=requests.get("https://data.rijksmuseum.nl/search/collection",params={"objectNumber":no}).json()["orderedItems"]
    o=requests.get(s[0]["id"].replace("//id.","//data.")).json()
    print("##",no,[(r.get("classified_as",[{}])[0].get("id","")[-9:],r.get("language",[{}])[0].get("id","")[-9:],r.get("content","")[:90]) for r in o.get("referred_to_by",[])],[ [n["@value"] for t in p.get("technique",[]) for n in t.get("notation",[])] for p in o["produced_by"].get("part",[])])
