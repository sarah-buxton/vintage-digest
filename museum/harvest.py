"""Collects candidate pictures from the museums' own data services and lays them out on contact sheets.
Keeps only: public domain, artist dead 70+ years, file passes the 90% print test, not sent before."""
import csv, io, json, re, sys, time, random, pathlib, collections, concurrent.futures as cf
import requests
from PIL import Image, ImageDraw, ImageFile, ImageFont
import common as C
csv.field_size_limit(10**9); Image.MAX_IMAGE_PIXELS = None
OUT = pathlib.Path("work"); OUT.mkdir(exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "museum-picks (personal use; github.com/sarah-buxton/vintage-digest)"
YEAR = C.cutoff(); random.seed(time.strftime("%G%V")); PER_ARTIST = 4
FULL = False   # archive.py sets this to True: no small samples, take as much as each museum gives

SCIENCE = False   # archive.py <museum> science: look for science and physics subjects by any artist instead
SCI = re.compile(r"\bcomet|\bkomeet|\bkomet|\bplanet|planeten|planeet|tele[sk]cop|telescoop|teleskop|kikkert|astronom|astrophys|eclips|verduister|formørkelse|\bphysics|natuurkund|\bfysik|electric|elektri|electro-mag|\bmagnet(?!ic pers)|magneet|\boptic(s|al)\b|\boptiek|microscop|mikroskop"
 r"|air.?pump|luchtpomp|luftpumpe|pendulum|perpetu\w+ m(otion|obile)|geometr|meetkund|polyhed|perspecti\w+ (construct|diagram|stud|figure)|sun.?dial|zonnewijzer|\bsolur|\bglobes?\b|hemelbol|hemelglobe|armillar|sterrenbeeld|constellation|stjernebilled|celestial (map|chart|sphere|globe)|balloon|luchtballon|luftballon|montgolfi|aeronaut|laborator|alchem|alchimist|alkymist"
 r"|\bscien(ce|ces|tific|tist)|wetenschap|videnskab|meteor|aurora borealis|noorderlicht|nordlys|isaac newton|galile[oi]|\bkepler|copernic|kopernik|huygens|tycho|archimedes|euclid|pythagoras|ptolem(y|aeus)|descartes|thermomet|baromet|experiment|camera obscura|magic lantern|toverlantaarn|laterna magica|\bprisms?\b|gravit(y|ation)|solar system|cosmo(s\b|graph|log)|universe|heelal|mathemati|wiskund", re.I)
SCI_TAGS = {"Science","Globes","Astronomy","Telescopes","Geometry","Mathematics","Astronomers","Scientists","Planets","Alchemy","Hot Air Balloons","Balloons",
 "Planet","Comet","Physics","Optics","Electricity","Scientist","Astronomer","Hot air balloon","Ballooning"}
WORDS = "comet komeet planet planeet planeten telescope telescoop astronomer astronoom sterrenkundige eclipse zonsverduistering maansverduistering physics natuurkunde electric elektriciteit magnet magneet microscope microscoop luchtpomp geometry meetkunde zonnewijzer globe hemelglobe sterrenbeeld constellation balloon luchtballon ballon laboratory laboratorium alchemist science wetenschap meteor noorderlicht newton galilei kepler copernicus huygens archimedes euclides ptolemaeus descartes thermometer barometer experiment toverlantaarn mathematics wiskunde kosmos cosmos".split()

ARTISTS = ["Schiele","Kirchner","Vallotton","Kollwitz","Rodin","Matisse","Modigliani","Munch","Redon","Goya","Whistler","Toulouse-Lautrec","Degas",
 "Valadon","Beardsley","Klimt","Klee","Kandinsky","Feininger","Marc","Macke","Mueller","Corinth","Zorn","Steinlen","Gauguin","Manet","Morisot","Cassatt",
 "Hokusai","Goyo","Goyō","Hiroshige","Utamaro","Hashiguchi","Sengai","Hakuin","Mesquita","Graag","Toorop","Gestel","Israels","Breitner","Hoytema","Rops","Bresdin","Hugo",
 "Rembrandt","Daumier","Seurat","Cézanne","Cezanne","Pissarro","Barlach","Ensor","Hammershøi","Hammershoi","Willumsen","Bellows","Marin","Sloan","Demuth","Maillol","Gaudier",
 "Lehmbruck","Schlemmer","Kubin","Bonnard","Rivière","Riviere","Nicholson","Gwen John","Rosetsu","Kyosai","Yoshitoshi","Tiepolo","Fuseli","Blake","Gillot","Freundlich","Mondriaan","Mondrian","Larsson","Strindberg","Weie","Lundstrøm","Prud'hon","Delacroix","Ingres","Gericault","Géricault"]
ART_RE = re.compile("|".join(r"\b" + re.escape(a) + r"\b" for a in ARTISTS), re.I)

def get(u, tries=3, **k):
    for i in range(tries):
        try:
            r = S.get(u, timeout=60, **k)
            if r.status_code == 200: return r
            if r.status_code in (403, 404, 410): return None
        except requests.RequestException: pass
        time.sleep(2 * (i + 1))
    return None
def js(u, **k):
    r = get(u, **k)
    try: return r.json() if r is not None else None
    except ValueError: return None
def num(x):
    try: return float(str(x).replace(",", "."))
    except (TypeError, ValueError): return None
def pairs(txt):
    """'11.5 x 21.4 cm' written height first -> [(w, h)]"""
    return [(num(b), num(a)) for a, b in re.findall(r"([\d.,]+)\s*[×x]\s*([\d.,]+)\s*(?:[×x]\s*[\d.,]+\s*)?cm", txt or "")]

def cleveland():
    seen = {}
    qs = [dict(q=q, type=t) for q in ("nude", "bather", "Venus", "ink", "woodcut", "charcoal") for t in ("Drawing", "Print")]
    qs += [dict(artists=a, type=t) for a in ARTISTS for t in ("Drawing", "Print")] + [dict(q="Japan", type="Painting"), dict(q="ink on paper", type="Painting"), dict(department="Japanese Art", type="Print")]
    if SCIENCE: qs = [dict(q=w, type=t) for w in WORDS + ["astronomy", "optics", "electricity", "air pump", "scientist", "tycho brahe"] for t in ("Drawing", "Print", "Painting")]
    for q in qs:
        d = js("https://openaccess-api.clevelandart.org/api/artworks/", params={**q, "cc0": 1, "has_image": 1, "limit": 1000 if FULL else 60})
        for o in (d or {}).get("data", []): seen[o["id"]] = o
    for o in seen.values():
        cr = (o.get("creators") or [{}])[0]; im = o.get("images") or {}; pr, fu = im.get("print"), im.get("full")
        if not pr or not im.get("web") or not num(pr.get("width")) or not num(pr.get("height")): continue
        dm = [(num(v.get("width")) * 100, num(v.get("height")) * 100) for v in (o.get("dimensions") or {}).values() if isinstance(v, dict) and num(v.get("width")) and num(v.get("height"))]
        base = dict(id="cleveland:" + o["accession_number"], museum="Cleveland Museum of Art", number=o["accession_number"], title=o["title"], artist=re.sub(r"\s*\(.*", "", cr.get("description") or "Unknown artist"),
            died=num(cr.get("death_year")), date=o.get("creation_date") or "", medium=o.get("technique") or "", page=o["url"], about=" ".join(o.get(k) or "" for k in ("description", "did_you_know")).strip(), thumb=im["web"]["url"], dims=dm)
        c = {**base, "px": (int(pr["width"]), int(pr["height"])), "file": pr["url"], "kind": "JPG"}
        q = C.quality(*c["px"], dm, base["medium"])
        if fu and num(fu.get("width")) and num(fu.get("height")) and not (q and q["ok"]): c.update(px=(int(fu["width"]), int(fu["height"])), file=fu["url"], kind="TIF, " + str(int(fu.get("filesize") or 0) // 10**6) + " MB")
        yield c

def smk():
    seen = {}
    flt = "[public_domain:true],[has_image:true]"
    for q in ["nude", "nøgen kvinde", "akt", "badende", "venus", "træsnit", "tusch", "pensel", "litografi", "kul"] + ARTISTS if not SCIENCE else WORDS + ["kometer", "måneformørkelse", "stjernekikkert", "luftballon", "alkymist", "fysik", "videnskab", "tycho brahe", "himmelglobus", "elektricitet", "nordlys"]:
        d = js("https://api.smk.dk/api/v1/art/search/", params={"keys": q, "filters": flt, "offset": 0, "rows": 1000 if FULL else 80})
        for o in (d or {}).get("items", []): seen[o["object_number"]] = o
    for o in seen.values():
        p = (o.get("production") or [{}])[0]; ts = o.get("titles") or []
        if not o.get("image_iiif_id") or not p.get("creator") or not o.get("image_width"): continue
        ts = [x for x in ts if x.get("title")]; t = next((x["title"] for x in ts if re.match("engelsk|english", x.get("language") or "")), None) or (ts[-1]["title"] if ts else "Untitled")
        g = collections.defaultdict(dict)
        for d in o.get("dimensions") or []:
            v = num(d.get("value"))
            if v: g[d.get("part")][d.get("type")] = v / (10 if d.get("unit") == "millimeter" else 1)
        dm = [(x.get("bredde"), x.get("højde")) for x in g.values()]
        name = " ".join(x for x in (p.get("creator_forename"), p.get("creator_surname")) if x) or p["creator"]
        dt = (o.get("production_date") or [{}])[0].get("period") or ""
        yield dict(id="smk:" + o["object_number"], museum="SMK, Copenhagen", number=o["object_number"], title=t, alt=" ".join(x["title"] for x in ts), artist=name, died=num((p.get("creator_date_of_death") or "")[:4]), date=dt,
            medium=", ".join(o.get("techniques") or []), page=o.get("frontend_url") or "https://open.smk.dk/artwork/image/" + o["object_number"], thumb=o["image_iiif_id"] + "/full/!900,900/0/default.jpg", dims=dm, px=(o["image_width"], o["image_height"]), file=o["image_native"], kind="JPG")

def nga():
    b = "https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/"
    rd = lambda f: csv.DictReader(io.StringIO(get(b + f).content.decode("utf8")))
    im = {r["depictstmsobjectid"]: r for r in rd("published_images.csv") if r["openaccess"] == "1" and r["viewtype"] == "primary"}
    died = {r["constituentid"]: num(r["endyear"]) for r in rd("constituents.csv")}
    style = {r["objectid"]: r["term"] for r in rd("objects_terms.csv") if r["termtype"] == "Style"}
    who = {}
    for r in rd("objects_constituents.csv"):
        if r["roletype"] == "artist" and r["displayorder"] in ("1", "0") : who.setdefault(r["objectid"], died.get(r["constituentid"]))
    tagged = {r["objectid"] for r in rd("objects_terms.csv") if r["termtype"] in ("Keyword", "Theme") and r["term"] in SCI_TAGS} if SCIENCE else set()
    ob = [r for r in rd("objects.csv") if r["objectid"] in im and r["classification"] in ("Drawing", "Print", "Painting") and
          ((r["objectid"] in tagged or SCI.search(r["title"])) if SCIENCE else (ART_RE.search(r["attribution"]) or (C.NUDE.search(r["title"]) and not C.MALE.search(r["title"]))))]
    for r in ob:
        i = im[r["objectid"]]; w, h = int(i["width"] or 0), int(i["height"] or 0)
        if not w or not h: continue
        k = min(1, 4096 / max(w, h))          # the museum's server gives at most 4096 px on the long side
        yield dict(id="nga:" + r["accessionnum"], museum="National Gallery of Art, Washington", number=r["accessionnum"], title=r["title"], artist=r["attribution"], died=who.get(r["objectid"]), date=r["displaydate"], medium=r["medium"],
            tagged=r["objectid"] in tagged, page=f"https://www.nga.gov/collection/art-object-page.{r['objectid']}.html", movement=style.get(r["objectid"], ""), thumb=i["iiifurl"] + "/full/!900,900/0/default.jpg", dims=pairs(r["dimensions"]), px=(int(w * k), int(h * k)), file=i["iiifurl"] + "/full/max/0/default.jpg", kind="JPG")

def met():
    r = S.get("https://media.githubusercontent.com/media/metmuseum/openaccess/master/MetObjects.csv", timeout=600)
    rows = [x for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))) if x["Is Public Domain"] == "True" and x["Department"] in ("Drawings and Prints", "Asian Art", "Robert Lehman Collection", "European Paintings", "Modern and Contemporary Art")
            and ((SCI.search(x["Title"]) or SCI_TAGS & set((x["Tags"] or "").split("|"))) if SCIENCE else ART_RE.search(x["Artist Display Name"]) or (C.NUDE.search(x["Title"]) and not C.MALE.search(x["Title"]) and x["Department"] == "Drawings and Prints"))]
    random.shuffle(rows); n = collections.Counter(); pick = []
    for x in rows:
        a = x["Artist Display Name"].split("|")[0]; isn = C.category(x["Title"], x["Medium"]) == "nude"
        if (FULL or n[a, isn] < PER_ARTIST + 2) and pairs(x["Dimensions"]): n[a, isn] += 1; pick.append(x)
    print("met: matching rows", len(rows), "with a size", len(pick), flush=True)
    api = "https://collectionapi.metmuseum.org/public/collection/v1/objects/"; said_no = [0]; t0 = time.time()
    if FULL: pick = [x for x in pick if any(w and h and max(w, h) >= 14 for w, h in pairs(x["Dimensions"]))]
    def slowly(u):     # the Met turns fast requests away: ask one at a time, wait when refused, give up if it keeps refusing
        if said_no[0] >= 5 or time.time() - t0 > 140 * 60: return None
        time.sleep(0.6)
        try: r = S.get(u, timeout=60)
        except requests.RequestException: return None
        if r.status_code in (403, 429):
            said_no[0] += 1; print("met refused", r.status_code, "time", said_no[0], flush=True); time.sleep(120); return None
        said_no[0] = 0
        try: return r.json()
        except ValueError: return None
    def one(x):
        o = slowly(api + x["Object ID"]) if FULL else js(api + x["Object ID"])
        if not o or not o.get("primaryImage") or not o.get("isPublicDomain"): return
        try:
            p = ImageFile.Parser(); rr = S.get(requests.utils.requote_uri(o["primaryImage"]), stream=True, timeout=60)
            for ch in rr.iter_content(16384):
                p.feed(ch)
                if p.image: break
            rr.close(); px = p.image.size
        except Exception: return
        return dict(id="met:" + o["accessionNumber"], museum="The Met, New York", number=o["accessionNumber"], title=o["title"], artist=" ".join(x for x in (o.get("artistPrefix"), o["artistDisplayName"]) if x) or "Unknown artist", died=num((o.get("artistEndDate") or "").strip()[:4]), date=o["objectDate"], medium=o["medium"],
            tagged=SCIENCE, page=o["objectURL"], thumb=requests.utils.requote_uri(o["primaryImageSmall"]), dims=pairs(o["dimensions"]), px=px, file=requests.utils.requote_uri(o["primaryImage"]), kind="JPG")
    with cf.ThreadPoolExecutor(1 if FULL else 4) as ex:
        for r in ex.map(lambda x: safe(one, x), pick if FULL else pick[:420]):
            if r: yield r

RIJKS = {"Samuel Jessurun de Mesquita":1944,"Julie de Graag":1924,"Jan Toorop":1928,"Leo Gestel":1941,"Isaac Israels":1934,"George Hendrik Breitner":1923,"Theo van Hoytema":1917,"Félix Vallotton":1925,"Käthe Kollwitz":1945,"Hashiguchi Goyô":1921,
 "Hashiguchi Goyo":1921,"Odilon Redon":1916,"Félicien Rops":1898,"James Abbott McNeill Whistler":1903,"Francisco José de Goya y Lucientes":1828,"Katsushika Hokusai":1849,"Kitagawa Utamaro":1806,"Théophile Alexandre Steinlen":1923,"Henri de Toulouse-Lautrec":1901,
 "Rembrandt van Rijn":1669,"Ernst Ludwig Kirchner":1938,"Edvard Munch":1944,"Auguste Rodin":1917,"Rodolphe Bresdin":1885,"Richard Nicolaüs Roland Holst":1938,"Johan Thorn Prikker":1932,"Simon Moulijn":1948,"Willem Witsen":1923,"Gerrit Willem Dijsselhof":1924,"Reijer Stolk":1945,"Henri Matisse":1954,"Paul Gauguin":1903,"Anders Zorn":1920,"James Ensor":1949,"Ohara Koson":1945,"Jacoba van Heemskerck van Beest":1923}
def rijks():
    b = "https://data.rijksmuseum.nl/"; jobs = {}
    def ids(p, cap):
        d = js(b + "search/collection", params={**p, "imageAvailable": "true"}); r = [x["id"].rsplit("/", 1)[1] for x in (d or {}).get("orderedItems", [])]
        random.shuffle(r); return r[:100 if FULL else cap]
    if SCIENCE:
        for w in WORDS:
            for t in ("print", "drawing", "painting"):
                for i in ids({"title": w, "type": t}, 100): jobs[i] = None
    people = {}
    def person(prod):       # who made it and when they died, for works found by subject
        for p in prod.get("part", [prod]):
            for m in p.get("carried_out_by", []):
                name = next((n["@value"] for n in m.get("notation", []) if n.get("@language") == "en"), "")
                if m["id"] not in people: people[m["id"]] = num((((js(m["id"].replace("//id.", "//data.")) or {}).get("died") or {}).get("timespan") or {}).get("end_of_the_end", "")[:4])
                if name and people[m["id"]]: return name, people[m["id"]]
        return "Unknown artist", None
    for a, y in ({} if SCIENCE else RIJKS).items():
        for t, cap in (("print", 9), ("drawing", 7)):
            for i in ids({"creator": a, "type": t}, cap): jobs[i] = (a, y)
        for w in ("naakt", "nude", "badende"):
            for i in ids({"creator": a, "title": w}, 8): jobs[i] = (a, y)
    def one(i):
        o = js(b + i)
        if not o or not o.get("shows"): return
        v = js(o["shows"][0]["id"].replace("//id.", "//data."))
        if not v or not any("publicdomain" in c.get("id", "") for s in v.get("subject_to", []) for c in s.get("classified_as", [])): return
        try: ap = js(v["digitally_shown_by"][0]["id"].replace("//id.", "//data."))["access_point"][0]["id"]
        except (KeyError, IndexError, TypeError): return
        base = ap.split("/full/")[0]; info = js(base + "/info.json")
        if not info: return
        lab = lambda x: next((n["@value"] for n in x.get("notation", []) if n.get("@language") == "en"), "")
        dm = {}
        for d in o.get("dimension", []):
            k = lab((d.get("classified_as") or [{}])[0]); val = num(d.get("value"))
            if k in ("height", "width") and val and k not in dm: dm[k] = val / (10 if d.get("unit", {}).get("id", "").endswith("300379097") else 1)
        ti = [x for x in o["identified_by"] if x["type"] == "Name"]; en = [x["content"] for x in ti if any(l["id"].endswith("300388277") for l in x.get("language", []))]
        nos = [x["content"] for x in o["identified_by"] if x["type"] == "Identifier"]; no = next((x for x in nos if re.match(r"[A-Z]{2,}-", x)), nos[0]); prod = o.get("produced_by", {})
        tech = ", ".join(dict.fromkeys(lab(t) for p in prod.get("part", [prod]) for t in p.get("technique", []) if lab(t) and "maker" not in lab(t) and "artist" not in lab(t)))
        said = next((r["content"] for r in o.get("referred_to_by", []) if any(k.get("id", "").endswith("300435429") for k in r.get("classified_as", []))), "")
        mat = ", ".join(lab(m) for m in o.get("made_of", []) if lab(m)); date = next((x["content"] for x in prod.get("timespan", {}).get("identified_by", [])), "")
        a, y = jobs[i] or person(prod)
        return dict(id="rijks:" + no, museum="Rijksmuseum, Amsterdam", number=no, title=(en or [x["content"] for x in ti] or ["Untitled"])[0], alt=" ".join(x["content"] for x in ti), artist=a, died=y, date=date, medium=said or ", ".join(x for x in (tech, mat) if x),
            page="https://www.rijksmuseum.nl/en/collection/" + no, thumb=base + "/full/!900,900/0/default.jpg", dims=[(dm.get("width"), dm.get("height"))], px=(info["width"], info["height"]), file=ap, kind="JPG")
    with cf.ThreadPoolExecutor(6) as ex:
        for r in ex.map(lambda i: safe(one, i), jobs):
            if r: yield r
def safe(f, *a):
    try: return f(*a)
    except Exception as e: print("  skipped", a, type(e).__name__, e); return None

def main():
    only = sys.argv[1:]; sent = C.load_sent(); keep = []; stats = {}
    for f in (rijks, cleveland, nga, smk, met):
        if only and f.__name__ not in only: continue
        t0 = time.time(); st = collections.Counter(); pool = []
        try:
            for c in f():
                st["found"] += 1
                if not c["died"] or c["died"] > YEAR: st["in copyright or artist's death year unknown"] += 1; continue
                q = C.quality(*c["px"], c["dims"], c["medium"])
                if not q: st["size missing or picture shape doesn't match"] += 1; continue
                if max(q["w_cm"], q["h_cm"]) < 14: st["tiny original"] += 1; continue
                if not q["ok"]: st["file too small"] += 1; continue
                c.update(q); c.pop("dims"); c["cat"] = C.category(c["title"] + " " + c.pop("alt", ""), c["medium"]); pool.append(c)
        except Exception as e: st["ERROR " + type(e).__name__ + str(e)[:120]] += 1
        random.shuffle(pool); n = collections.Counter(); k = collections.Counter(); got = []
        for c in pool:
            if n[c["artist"], c["cat"]] >= PER_ARTIST or k[c["cat"]] >= {"nude": 32, "ink": 32, "surprise": 20}[c["cat"]]: continue
            r = get(c["thumb"])
            try: im = Image.open(io.BytesIO(r.content)).convert("RGB")
            except Exception: st["picture wouldn't load"] += 1; continue
            c["hash"] = C.dhash(im)
            if C.repeat_of(c, sent) or C.repeat_of(c, got): st["repeat"] += 1; continue
            im.thumbnail((380, 380)); c["_im"] = im; n[c["artist"], c["cat"]] += 1; k[c["cat"]] += 1; got.append(c)
        st["kept"] = len(got); st["seconds"] = int(time.time() - t0); stats[f.__name__] = dict(st); print(f.__name__, dict(st), dict(k), flush=True); keep += got
    keep.sort(key=lambda c: (["nude", "ink", "surprise"].index(c["cat"]), c["museum"]))
    fnt = ImageFont.load_default(15)
    for s in range(0, len(keep), 20):
        sh = Image.new("RGB", (5 * 390, 4 * 440), "white"); d = ImageDraw.Draw(sh)
        for j, c in enumerate(keep[s:s + 20]):
            x, y = (j % 5) * 390 + 5, (j // 5) * 440 + 5; c["n"] = s + j; sh.paste(c["_im"], (x, y))
            d.text((x, y + 383), f"{c['n']}  {c['artist'][:36]}", "black", fnt); d.text((x, y + 402), c["title"][:46], "black", fnt); d.text((x, y + 419), f"{c['w_cm']}x{c['h_cm']}cm {c['museum'][:14]} {c['cat']}", "gray", fnt)
        sh.save(OUT / f"sheet_{s // 20:02d}.jpg", quality=80)
    for c in keep: c.pop("_im")
    (OUT / "candidates.json").write_text(json.dumps({"stats": stats, "items": keep}, ensure_ascii=False, indent=1))
    print("TOTAL", len(keep))
if __name__ == "__main__": main()
