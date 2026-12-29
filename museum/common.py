"""Shared rules for the museum picks: print quality, repeats, categories."""
import json, re, unicodedata, datetime, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
SENT = ROOT / "data" / "museum_sent.json"

def cutoff(today=None):
    """Last death year that is out of copyright in the Netherlands and UK (70 years, from 1 January)."""
    return (today or datetime.date.today()).year - 71

FINE = re.compile(r"pencil|graphite|silverpoint|metalpoint|etching|engraving|drypoint|\bpen\b|ets\b|gravure|radering|blyant|\bpen ", re.I)

def needed_ppi(w_cm, h_cm, medium):
    if max(w_cm, h_cm) > 100: return 100      # seen from further away
    return 200 if FINE.search(medium or "") else 150

def quality(px_w, px_h, dims, medium):
    """dims: list of (w_cm, h_cm). Uses the size whose shape matches the picture. None if nothing matches."""
    best = None
    for w, h in dims:
        if not w or not h: continue
        off = abs((px_w / px_h) / (w / h) - 1)
        if off <= 0.10 and (best is None or off < best[0]): best = (off, w, h)
    if not best: return None
    _, w, h = best
    ppi = min(px_w / (w / 2.54), px_h / (h / 2.54))
    need = needed_ppi(w, h, medium)
    return {"w_cm": round(w, 1), "h_cm": round(h, 1), "ppi90": int(ppi / 0.9), "need": need, "ok": ppi / 0.9 >= need,
            "max_w": int(px_w / need * 2.54), "max_h": int(px_h / need * 2.54)}

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def dhash(im):
    g = im.convert("L").resize((9, 8)); p = list(g.getdata())
    return "%016x" % sum(1 << i for i, (r, c) in enumerate((r, c) for r in range(8) for c in range(8)) if p[r*9+c] > p[r*9+c+1])

def near(a, b): return bin(int(a, 16) ^ int(b, 16)).count("1")

def load_sent(): return json.loads(SENT.read_text()) if SENT.exists() else []

def repeat_of(item, sent):
    """The record this repeats, or None. Catches the same object, and another copy of the same print."""
    for s in sent:
        if s["id"] == item["id"]: return s
        if s.get("hash") and item.get("hash"):
            d = near(s["hash"], item["hash"])
            same = norm(s["artist"]) == norm(item["artist"])
            if same and (d <= 6 or (d <= 14 and norm(s["title"]) == norm(item["title"]))): return s
    return None

NUDE = re.compile(r"\bnudes?\b|\bnaked\b|naakt|nøgen|\bnu\b|\bnue\b|\bakt\b|bather|baigneuse|bathing woman|woman bathing|after (the|her) bath|venus|odalisque|\bnymph", re.I)
MALE = re.compile(r"\bmale\b|\bman\b|\bmen\b|\bboys?\b|youth|mandlig|\bmand\b|\bmannelijk|\bjongen|child|\bgirls?\b|meisje|infant|putt|cupid|\bpige", re.I)
COLOR = re.compile(r"colou?r(?!less)|chromo|pastel|watercolou?r|gouache|\boil\b|tempera|aquarel|akvarel|kleur", re.I)
MONO = re.compile(r"\bink\b|inkt|woodcut|houtsnede|wood engraving|lithograph|lithografi|litho|etching|\bets\b|drypoint|droge naald|aquatint|charcoal|houtskool|chalk|krijt|conte|crayon|linocut|linoleum|mezzotint|monotype|radering|træsnit|pen\b|brush|penseel|blæk|graphite|kul\b", re.I)

def category(title, medium):
    if NUDE.search(title) and not MALE.search(title): return "nude"
    if MONO.search(medium or "") and not COLOR.search(medium or ""): return "ink"
    return "surprise"
