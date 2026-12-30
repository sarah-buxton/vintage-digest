"""Publishes an edition from a picks file and adds it to the record of everything sent.
usage: python museum/publish.py candidates.json picks.json YYYY-MM-DD
picks.json: [{"id": "...", "why": "one line", "top": true, "cat": "nude"}, ...]  (title, medium and cat only to translate or correct)"""
import json, sys, collections
import common as C
cand, picks, date = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
by = {c["id"]: c for c in cand["items"]}; sent = C.load_sent(); before = len(sent); items = []; bad = []
ED = C.ROOT / "docs" / "museum" / "editions"
if (ED / f"{date}.json").exists(): sys.exit(f"Edition {date} already exists.")
for p in picks:
    c = by.get(p["id"])
    if not c: bad.append(p["id"] + ": not a candidate"); continue
    r = C.repeat_of(c, sent)
    if r: bad.append(f"{c['id']}: repeats {r['id']} sent {r['sent']}"); continue
    if not c["ok"] or c["died"] > C.cutoff(): bad.append(c["id"] + ": fails the print or copyright rule"); continue
    items.append({**{k: c[k] for k in ("id","museum","number","title","artist","date","medium","page","thumb","file","kind","px","w_cm","h_cm","ppi90","need","max_w","max_h","cat")}, **({"movement": c["movement"]} if c.get("movement") else {}), **{k: v for k, v in p.items() if k in ("why","top","cat","title","medium","movement")}})
    sent.append({"id": c["id"], "artist": c["artist"], "title": c["title"], "museum": c["museum"], "hash": c["hash"], "sent": date})
if bad: sys.exit("Nothing published:\n" + "\n".join(bad))
ED.mkdir(parents=True, exist_ok=True)
(ED / f"{date}.json").write_text(json.dumps({"date": date, "items": items}, ensure_ascii=False, indent=1))
(ED / "index.json").write_text(json.dumps(sorted((f.stem for f in ED.glob("2*.json")), reverse=True)))
C.SENT.write_text(json.dumps(sent, ensure_ascii=False, indent=1))
print(len(items), "published;", dict(collections.Counter(i["cat"] for i in items)), dict(collections.Counter(i["museum"] for i in items)), "record:", before, "->", len(sent))
