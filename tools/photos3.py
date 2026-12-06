# Wider photo search, take 2: list every geotagged Wikimedia Commons file across London (grid of
# bounding boxes, split where dense), then match venues locally: the file must be geotagged within
# 150 m of the venue and its title must contain the venue's name. Free licences only.
import gzip, json, math, os, re, sys, time, unicodedata, urllib.parse, urllib.request
UA = {"User-Agent": "VenuPhotos/1.2 (https://github.com/charlierobertson-boop/venu; venue photo credits)"}
API = "https://commons.wikimedia.org/w/api.php?"
def get(url, tries=8):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: return r.read()
        except urllib.error.HTTPError as e:
            w = int(e.headers.get("Retry-After") or 0) or 20 * (i + 1)
            print("wait", e.code, w, file=sys.stderr); time.sleep(min(w, 120))
        except Exception as e:
            print("retry", e, file=sys.stderr); time.sleep(10 * (i + 1))
    return None
def J(q):
    b = get(API + urllib.parse.urlencode(q)); return json.loads(b) if b else None
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ").replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^(the|a|an) ", "", s)
GENERIC = set("pub bar cafe coffee restaurant pizza kitchen grill diner bistro tavern inn club lounge deli bakery chicken kebab sushi noodle noodles canteen eatery social tap house brasserie wine and of".split())
have = set(l.split("\t")[0] for l in open("photos.txt", encoding="utf-8"))
V = []
for l in open("places.txt", encoding="utf-8"):
    f = l.rstrip("\n").split("\t")
    if f[0] in have: continue
    try: lat, lon = float(f[6]), float(f[7])
    except: continue
    nm = norm(f[2])
    if len(nm) < 4 or all(w in GENERIC for w in nm.split()): continue
    V.append((f[0], f[2], nm, lat, lon))
print("venues to match", len(V), flush=True)
# 1. list geotagged files
DL, DO = 0.02, 0.03
cells = sorted(set((math.floor(la / DL), math.floor(lo / DO)) for _, _, _, la, lo in V))
print("cells", len(cells), flush=True)
files = {}
calls = 0
def box(t, l, b, r, depth=0):
    global calls
    j = J({"action": "query", "format": "json", "list": "geosearch", "gsbbox": f"{t}|{l}|{b}|{r}", "gsnamespace": 6, "gslimit": 500, "gsprimary": "primary"})
    calls += 1; time.sleep(0.25)
    res = (j or {}).get("query", {}).get("geosearch", [])
    for g in res: files[g["title"]] = (g["lat"], g["lon"])
    if len(res) >= 500 and depth < 7:
        mt, ml = (t + b) / 2, (l + r) / 2
        for a in [(t, l, mt, ml), (t, ml, mt, r), (mt, l, b, ml), (mt, ml, b, r)]: box(*a, depth + 1)
for k, (ci, cj) in enumerate(cells):
    b, l = ci * DL, cj * DO
    box(round(b + DL, 5), round(l, 5), round(b, 5), round(l + DO, 5))
    if k % 50 == 0: print("cell", k, "files", len(files), "calls", calls, flush=True)
with gzip.open("commons-geo.tsv.gz", "wt", encoding="utf-8") as fh:
    for t, (la, lo) in files.items(): fh.write(f"{t}\t{la}\t{lo}\n")
print("files listed", len(files), flush=True)
# 2. match locally
BAD = re.compile(r"\b(menu|receipt|logo|map|plan|interior|toilet|food|dish|plate|meal|beer|pint|glass)\b", re.I)
grid = {}
for t, (la, lo) in files.items(): grid.setdefault((round(la, 2), round(lo, 2)), []).append((t, la, lo))
def near(la, lo):
    for a in (-0.01, 0, 0.01):
        for b in (-0.01, 0, 0.01): yield from grid.get((round(la + a, 2), round(lo + b, 2)), [])
def dist(a, b, c, d):
    return math.hypot((a - c) * 111320, (b - d) * 111320 * math.cos(math.radians(a)))
match = {}
for i, name, nm, la, lo in V:
    best = None
    for t, fa, fo in near(la, lo):
        if not re.search(r"\.(jpe?g|png|webp)$", t, re.I): continue
        d = dist(la, lo, fa, fo)
        if d > 150: continue
        tt = norm(re.sub(r"geograph org uk \d+", "", norm(t[5:].rsplit(".", 1)[0])))
        if BAD.search(t) or not re.search(r"(^| )" + re.escape(nm) + r"( |$)", tt): continue
        if not best or d < best[1]: best = (t, d)
    if best: match[i] = (name,) + best
print("matches", len(match), flush=True)
# 3. licences and thumbnails
OK = re.compile(r"^(CC BY(-SA)? \d(\.\d)?.*|CC BY(-SA)?$|CC0.*|Public domain.*|PD.*)$", re.I)
os.makedirs("photos3", exist_ok=True)
out = open("photos3.txt", "w", encoding="utf-8")
M = list(match.items()); kept = 0
for k in range(0, len(M), 40):
    ch = M[k:k + 40]
    j = J({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 480, "iiextmetadatafilter": "LicenseShortName|Artist", "titles": "|".join(sorted(set(m[1] for _, m in ch)))})
    time.sleep(0.5)
    if not j: continue
    norm_ = {x["from"]: x["to"] for x in j["query"].get("normalized", [])}
    by = {p["title"]: p["imageinfo"][0] for p in j["query"]["pages"].values() if "imageinfo" in p}
    for i, (name, t, d) in ch:
        ii = by.get(norm_.get(t, t))
        if not ii: continue
        md = ii.get("extmetadata", {})
        lic = md.get("LicenseShortName", {}).get("value", "").strip()
        if not OK.match(lic) or re.search(r"\bN[CD]\b|NonCommercial|NoDeriv", lic, re.I): continue
        art = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", ""))).strip()[:80] or "Unknown"
        b = get(ii.get("thumburl") or ii["url"]); time.sleep(0.2)
        if not b or len(b) < 2000: continue
        open(f"photos3/{i}.jpg", "wb").write(b)
        out.write("\t".join(str(x).replace("\t", " ") for x in [i, art, lic, ii["descriptionurl"], name, t, round(d)]) + "\n"); out.flush()
        kept += 1
    print("kept", kept, "of", k + len(ch), flush=True)
print("photos kept", kept)
