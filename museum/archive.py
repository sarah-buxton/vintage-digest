"""Builds the archive: every picture a museum offers that passes the same rules as the picks (artist list or nude, free to
print, large enough file). One museum per run, one file each: docs/museum/archive/<museum>.json.
usage: python museum/archive.py rijks|cleveland|nga|smk|met [science]
"science" looks for science and physics subjects by any artist, and marks them with "sci". Subjects that only look like
science (a ship called Comet) are listed in data/museum_not_science.json and left out.
Running it again only adds: pictures already in the file stay, because favourites point to them."""
import collections, concurrent.futures as cf, datetime, io, json, re, sys, time
from PIL import Image
import common as C, harvest as H
H.FULL = True; H.SCIENCE = SCIENCE = "science" in sys.argv[2:]
NOT = C.ROOT / "data" / "museum_not_science.json"; NOT = set(json.loads(NOT.read_text())) if NOT.exists() else set()
FIGURE = re.compile(r"nøgne|\bnudes?\b|kvindelig model|modelstudie|modelfigur", re.I)
def fits(c):
    """In the remit: a listed artist, a nude, or black and white. Colour work by anyone else is left out."""
    return c["cat"] != "surprise" or bool(H.ART_RE.search(c["artist"])) or c["artist"] in H.RIJKS or bool(FIGURE.search(c["title"]))
who = sys.argv[1]; OUT = C.ROOT / "docs" / "museum" / "archive"; OUT.mkdir(parents=True, exist_ok=True); F = OUT / f"{who}.json"
KEYS = ("id","museum","title","artist","date","medium","page","thumb","file","kind","px","w_cm","h_cm","ppi90","need","max_w","max_h","cat","movement","hash","sci")
old = json.loads(F.read_text())["items"] if F.exists() else []
known = {c["id"]: c for c in old}; st = collections.Counter(); pool = []; t0 = time.time()
byfile = {c["file"]: c for c in old if who == "rijks" and not re.match(r"rijks:[A-Z]{2,}-", c["id"])}   # saved earlier under a wrong number
try:
    for c in getattr(H, who)():
        st["found"] += 1
        w = byfile.get(c["file"])
        if w and w["id"] != c["id"] and c["id"] not in known:
            w.update(was=w["id"], id=c["id"], page=c["page"]); known[c["id"]] = w; st["number corrected"] += 1   # "was" lets the page move favourites over
        if SCIENCE:
            text = " ".join((c["title"], c.get("alt", ""), c.get("about", "")))
            if c["id"] in NOT or not (c.get("tagged") or H.SCI.search(text)): st["not science"] += 1; continue
            c["sci"] = 1
            if c["id"] in known: known[c["id"]]["sci"] = 1
        if c["id"] in known: st["already in"] += 1; continue
        if not c["died"] or c["died"] > H.YEAR: st["in copyright or death year unknown"] += 1; continue
        q = C.quality(*c["px"], c["dims"], c["medium"])
        if not q: st["size missing or shape doesn't match"] += 1; continue
        if max(q["w_cm"], q["h_cm"]) < 14: st["tiny original"] += 1; continue
        if not q["ok"]: st["file too small"] += 1; continue
        c.update(q); c["cat"] = C.category(c["title"] + " " + c.get("alt", ""), c["medium"])
        if not SCIENCE and not fits(c): st["outside the remit"] += 1; continue
        known[c["id"]] = c; pool.append(c)
except Exception as e: st["ERROR " + type(e).__name__ + " " + str(e)[:150]] += 1
print(who, dict(st), "to open:", len(pool), int(time.time() - t0), "s", flush=True)

def look(c):   # opens the picture, small, to be sure it exists and to spot second copies of the same print
    r = H.get(c["thumb"].replace("/!900,900/", "/!300,300/"), tries=2)
    try: c["hash"] = C.dhash(Image.open(io.BytesIO(r.content)).convert("RGB")); return c
    except Exception: return None
by = collections.defaultdict(list)
for c in old: by[C.norm(c["artist"])].append(c)
new = []
with cf.ThreadPoolExecutor(5) as ex:
    for c in ex.map(look, pool):
        if not c: st["picture wouldn't load"] += 1; continue
        same = by[C.norm(c["artist"])]
        if C.repeat_of(c, same): st["second copy"] += 1; continue
        same.append(c); new.append(c)
items = old + [{k: c[k] for k in KEYS if c.get(k) not in (None, "")} for c in new]
st["added"] = len(new); st["total"] = len(items)
print(who, dict(st), dict(collections.Counter(c["cat"] for c in items)), int(time.time() - t0), "s")
if not items: sys.exit("Nothing found, file left alone.")
F.write_text(json.dumps({"museum": items[0]["museum"], "built": str(datetime.date.today()), "stats": st, "items": items}, ensure_ascii=False, separators=(",", ":")))
