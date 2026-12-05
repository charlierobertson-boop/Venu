# Finds free-licensed photos of each venue from OpenStreetMap -> Wikimedia Commons / Wikidata links,
# keeps only CC BY, CC BY-SA, CC0 and public-domain images, saves small thumbnails and a credits file.
import json, os, re, sys, time, urllib.parse, urllib.request
UA = {"User-Agent": "VenuPhotos/1.0 (GitHub Actions; venue photo credits)"}
def get(url, data=None, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            print("retry", url[:90], e, file=sys.stderr); time.sleep(3 * (i + 1))
    return None
def J(url, data=None):
    b = get(url, data); return json.loads(b) if b else None

ids = set(l.split("\t")[0] for l in open("places.txt", encoding="utf-8"))
A = 'nwr["amenity"~"^(restaurant|pub|bar|cafe|nightclub|fast_food|biergarten|food_court|ice_cream)$"]'
bb = "(51.28,-0.52,51.70,0.34)"
q = "[out:json][timeout:300];(" + "".join(f'{A}["{t}"]{bb};' for t in ["image", "wikimedia_commons", "wikidata"]) + ");out tags;"
ov = None
for ep in ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]:
    ov = J(ep, ("data=" + urllib.parse.quote(q)).encode())
    if ov and "elements" in ov: break
    time.sleep(10)
rows = [(e["type"][0] + str(e["id"]), e.get("tags", {})) for e in ov["elements"]]
rows = [r for r in rows if r[0] in ids]
print("tagged venues in Venu:", len(rows))

file, cat, wd = {}, {}, {}
for i, t in rows:
    wc, img, qid = t.get("wikimedia_commons", ""), t.get("image", ""), t.get("wikidata", "")
    if wc.lower().startswith("file:"): file[i] = wc[5:]
    elif re.search(r"upload\.wikimedia\.org/wikipedia/commons/.", img): file[i] = urllib.parse.unquote(img.rsplit("/", 1)[1])
    elif re.search(r"(wikipedia|wikimedia)\.org/wiki/File:", img, re.I): file[i] = urllib.parse.unquote(re.split(r"File:", img, flags=re.I)[1]).replace("_", " ")
    if i not in file and wc.lower().startswith("category:"): cat[i] = wc
    if i not in file and qid: wd[i] = qid
W = list(wd.items())
for k in range(0, len(W), 50):
    ch = W[k:k + 50]
    j = J("https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims&ids=" + "|".join(q for _, q in ch))
    if not j: continue
    for i, qid in ch:
        c = j.get("entities", {}).get(qid, {}).get("claims", {})
        if "P18" in c and c["P18"][0]["mainsnak"].get("datavalue"): file[i] = c["P18"][0]["mainsnak"]["datavalue"]["value"]
        elif "P373" in c and i not in cat and c["P373"][0]["mainsnak"].get("datavalue"): cat[i] = "Category:" + c["P373"][0]["mainsnak"]["datavalue"]["value"]
    time.sleep(0.5)
for i, c in cat.items():
    if i in file: continue
    j = J("https://commons.wikimedia.org/w/api.php?action=query&format=json&list=categorymembers&cmtype=file&cmlimit=10&cmtitle=" + urllib.parse.quote(c))
    m = [x["title"] for x in (j or {}).get("query", {}).get("categorymembers", []) if re.search(r"\.(jpe?g|png|webp)$", x["title"], re.I)]
    if m: file[i] = m[0][5:]
    time.sleep(0.3)
print("candidate files:", len(file))

OK = re.compile(r"^(CC BY(-SA)? \d(\.\d)?.*|CC BY(-SA)?$|CC0.*|Public domain.*|PD.*)$", re.I)
os.makedirs("photos", exist_ok=True)
out = []
F = list(file.items())
for k in range(0, len(F), 40):
    ch = F[k:k + 40]
    titles = "|".join(sorted(set("File:" + f for _, f in ch)))
    j = J("https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo&iiprop=url|extmetadata|mime&iiurlwidth=480&iiextmetadatafilter=LicenseShortName|Artist&titles=" + urllib.parse.quote(titles))
    if not j: continue
    norm = {x["from"]: x["to"] for x in j["query"].get("normalized", [])}
    by = {p["title"]: p["imageinfo"][0] for p in j["query"]["pages"].values() if "imageinfo" in p}
    for i, f in ch:
        ii = by.get(norm.get("File:" + f, "File:" + f))
        if not ii: continue
        md = ii.get("extmetadata", {})
        lic = md.get("LicenseShortName", {}).get("value", "").strip()
        if not OK.match(lic) or re.search(r"\bN[CD]\b|NonCommercial|NoDeriv", lic, re.I): continue
        art = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", ""))).strip()[:80] or "Unknown"
        b = get(ii.get("thumburl") or ii["url"])
        if not b or len(b) < 2000: continue
        open(f"photos/{i}.jpg", "wb").write(b)
        out.append([i, art, lic, ii["descriptionurl"]])
        time.sleep(0.2)
    print("kept so far", len(out))
with open("photos.txt", "w", encoding="utf-8") as fh:
    for r in out: fh.write("\t".join(x.replace("\t", " ") for x in r) + "\n")
print("photos kept:", len(out))
