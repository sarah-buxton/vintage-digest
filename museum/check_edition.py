"""Runs after an edition is published: opens every full-size file and corrects its measurements, and keeps a small
display copy of pictures from museums whose image server is unreliable. Writes docs/museum/check.json."""
import io, json, time, requests
from PIL import Image
import common as C
Image.MAX_IMAGE_PIXELS = None
KEEP_COPY = ("SMK",)
S = requests.Session(); S.headers["User-Agent"] = "museum-picks (personal use; github.com/sarah-buxton/vintage-digest)"
M = C.ROOT / "docs" / "museum"; date = json.loads((M / "editions" / "index.json").read_text())[0]
F = M / "editions" / f"{date}.json"; ed = json.loads(F.read_text()); problems = []
DOWN = set()
def fetch(u, tries=3):
    host = u.split("/")[2]
    if host in DOWN: raise RuntimeError("server not answering")
    for i in range(tries):
        try:
            r = S.get(u, timeout=60)
            if r.status_code == 200: return r.content
            why = r.status_code
        except requests.RequestException as e: why = type(e).__name__
        time.sleep(10)
    if not isinstance(why, int) or why >= 500: DOWN.add(host)
    raise RuntimeError(why)
for p in ed["items"]:
    src = p.get("thumb_src") or p["thumb"]
    if p["museum"].startswith(KEEP_COPY) and (p["thumb"].startswith("http") or p.get("small")):
        try:
            im = Image.open(io.BytesIO(fetch(src))).convert("RGB"); im.thumbnail((900, 900))
            out = M / "img" / f"{C.norm(p['id']).replace(' ', '-')}.jpg"; out.parent.mkdir(exist_ok=True); im.save(out, quality=82); p["thumb"] = "img/" + out.name; p["thumb_src"] = src; p.pop("small", None)
        except Exception as e: problems.append(f"{p['id']}: display picture not reachable ({e})")
    if p["kind"] != "JPG": continue
    try:
        w, h = Image.open(io.BytesIO(fetch(p["file"]))).size
        if abs(w - p["px"][0]) > 2 or abs(h - p["px"][1]) > 2:
            q = C.quality(w, h, [(p["w_cm"], p["h_cm"])], p["medium"]) or {"ok": False}
            print("corrected", p["id"], p["px"], "->", [w, h], q); p["px"] = [w, h]
            p.update({k: q[k] for k in ("ppi90", "max_w", "max_h") if k in q})
            if q.get("ppi90", 0) < p["need"]: problems.append(f"{p['id']}: real file is too small")
    except Exception as e: problems.append(f"{p['id']}: full-size file not reachable ({e})")
F.write_text(json.dumps(ed, ensure_ascii=False, indent=1))
(M / "check.json").write_text(json.dumps({"edition": date, "pictures": len(ed["items"]), "problems": problems}, ensure_ascii=False, indent=1))
print("CHECKED", len(ed["items"]), "problems:", problems)
