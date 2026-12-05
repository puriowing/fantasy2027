import json, os, glob, urllib.request, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ids = {str(p.get("mlbId") or p["id"]).split("-")[0] for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}
for f in glob.glob(os.path.join(ROOT, "data", "*", "players.json")):
    ids |= {str(p["mlbId"]) for p in json.load(open(f)).values()}
out = {}
L = sorted(ids)
for i in range(0, len(L), 200):
    vals = " ".join(f'"{x}"' for x in L[i:i + 200])
    q = f'SELECT ?id ?img WHERE {{ VALUES ?id {{ {vals} }} ?it wdt:P3541 ?id; wdt:P18 ?img }}'
    url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q)
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fantasy-league-photos/1.0"}), timeout=90))
    for b in r["results"]["bindings"]:
        fn = urllib.parse.unquote(b["img"]["value"].rsplit("/", 1)[1])
        out.setdefault(b["id"]["value"], fn)
json.dump(out, open(os.path.join(ROOT, "data", "photos.json"), "w"), separators=(",", ":"))
print(len(L), "players", len(out), "photos")
