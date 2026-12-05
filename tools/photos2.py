# Wider photo search: for each venue without a photo, search Wikimedia Commons (which also holds
# most Geograph photos) for files geotagged within 200 m whose title contains the venue's name.
# Keeps only CC BY, CC BY-SA, CC0 and public-domain files. Output: photos2/<id>.jpg and photos2-<shard>.txt
import json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
SH, N = int(sys.argv[1]), int(sys.argv[2])
UA = {"User-Agent": "VenuPhotos/1.1 (GitHub Actions; venue photo credits)"}
def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: return r.read()
        except Exception as e:
            print("retry", url[:80], e, file=sys.stderr); time.sleep(5 * (i + 1))
    return None
def J(url):
    b = get(url); return json.loads(b) if b else None
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ").replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^(the|a|an) ", "", s)
GENERIC = set("pub bar cafe coffee restaurant pizza kitchen grill diner bistro the tavern inn club lounge deli bakery chicken kebab sushi noodle noodles canteen eatery social tap house brasserie cafe bar wine bar".split())
have = set(l.split("\t")[0] for l in open("photos.txt", encoding="utf-8"))
P = []
for k, l in enumerate(open("places.txt", encoding="utf-8")):
    f = l.rstrip("\n").split("\t")
    if k % N != SH or f[0] in have: continue
    try: lat, lon = float(f[6]), float(f[7])
    except: continue
    nm = norm(f[2])
    if len(nm) < 4 or nm in GENERIC or all(w in GENERIC for w in nm.split()): continue
    P.append((f[0], f[2], nm, lat, lon))
print("shard", SH, "venues", len(P))
OK = re.compile(r"^(CC BY(-SA)? \d(\.\d)?.*|CC BY(-SA)?$|CC0.*|Public domain.*|PD.*)$", re.I)
BAD = re.compile(r"\b(menu|receipt|logo|map|plan|sign only|interior of the toilet)\b", re.I)
os.makedirs("photos2", exist_ok=True)
out = open(f"photos2-{SH}.txt", "w", encoding="utf-8")
kept = 0
for n, (i, name, nm, lat, lon) in enumerate(P):
    q = f'"{nm}" nearcoord:0.2km,{lat:.5f},{lon:.5f}'
    j = J("https://commons.wikimedia.org/w/api.php?action=query&format=json&list=search&srnamespace=6&srlimit=10&srsearch=" + urllib.parse.quote(q))
    time.sleep(0.6)
    if not j: continue
    best = None
    for r in j.get("query", {}).get("search", []):
        t = r["title"]
        if not re.search(r"\.(jpe?g|png|webp)$", t, re.I) or BAD.search(t): continue
        if re.search(r"(^| )" + re.escape(nm) + r"( |$)", norm(t[5:].rsplit(".", 1)[0])):
            best = t; break
    if not best: continue
    j = J("https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=480&iiextmetadatafilter=LicenseShortName|Artist&titles=" + urllib.parse.quote(best))
    if not j: continue
    ii = next((p["imageinfo"][0] for p in j["query"]["pages"].values() if "imageinfo" in p), None)
    if not ii: continue
    md = ii.get("extmetadata", {})
    lic = md.get("LicenseShortName", {}).get("value", "").strip()
    if not OK.match(lic) or re.search(r"\bN[CD]\b|NonCommercial|NoDeriv", lic, re.I): continue
    art = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", ""))).strip()[:80] or "Unknown"
    b = get(ii.get("thumburl") or ii["url"])
    if not b or len(b) < 2000: continue
    open(f"photos2/{i}.jpg", "wb").write(b)
    out.write("\t".join(x.replace("\t", " ") for x in [i, art, lic, ii["descriptionurl"], name, best]) + "\n"); out.flush()
    kept += 1
    if n % 200 == 0: print(n, "checked,", kept, "kept", flush=True)
print("shard", SH, "kept", kept)
