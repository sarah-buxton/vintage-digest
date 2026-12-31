"""Keeps small display copies (500 px) of Copenhagen's archive pictures in docs/museum/archive/img, because its image server
can't serve many at once. Adds "small" to each item. Safe to run again: only fetches what is missing."""
import concurrent.futures as cf, io, json, time
from PIL import Image
import common as C, harvest as H
A = C.ROOT / "docs" / "museum" / "archive"; F = A / "smk.json"; (A / "img").mkdir(exist_ok=True)
d = json.loads(F.read_text()); t0 = time.time()
def one(p):
    out = A / "img" / (C.norm(p["id"]).replace(" ", "-") + ".jpg")
    if not out.exists():
        if time.time() - t0 > 75 * 60: return False
        r = H.get(p["thumb"].replace("/!900,900/", "/!500,500/"), tries=3)
        try: im = Image.open(io.BytesIO(r.content)).convert("RGB")
        except Exception: return False
        im.thumbnail((500, 500)); im.save(out, quality=78, optimize=True)
    p["small"] = "archive/img/" + out.name; return True
names = [C.norm(p["id"]) for p in d["items"]]; assert len(names) == len(set(names)), "two pictures would share a file name"
with cf.ThreadPoolExecutor(5) as ex: ok = list(ex.map(one, d["items"]))
F.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
print("copies", sum(ok), "of", len(ok), "missing", [p["id"] for p, o in zip(d["items"], ok) if not o][:20], int(time.time() - t0), "s")
