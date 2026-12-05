import json, os, glob, time, urllib.request, collections
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "players")
POOL = json.load(open(os.path.join(ROOT, "draft", "players.json")))
FRV = {}
for f in glob.glob(os.path.join(ROOT, "data", "frv_*.json")):
    y = os.path.basename(f)[4:8]
    for k, v in json.load(open(f)).items(): FRV.setdefault(k, {})[y] = v
HK = ["gamesPlayed", "plateAppearances", "atBats", "runs", "hits", "doubles", "triples", "homeRuns", "rbi", "stolenBases", "caughtStealing",
      "baseOnBalls", "strikeOuts", "hitByPitch", "sacFlies", "totalBases"]
PK = ["gamesPitched", "gamesStarted", "wins", "losses", "saves", "holds", "blownSaves", "outs", "earnedRuns", "hits", "baseOnBalls",
      "strikeOuts", "hitBatsmen", "homeRuns"]


def get(url):
    for i in range(4):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "seam-fantasy"}), timeout=60).read())
        except Exception:
            time.sleep(2 + 3 * i)
    return None


def agg(splits, keys):
    by = collections.OrderedDict()
    for sp in splits:
        if (sp.get("sport") or {}).get("id") != 1: continue
        y = sp["season"]; r = by.setdefault(y, {"y": int(y), "teams": [], **{k: 0 for k in keys}})
        t = (sp.get("team") or {}).get("id")
        if t and t not in r["teams"]: r["teams"].append(t)
        for k in keys: r[k] += int(sp["stat"].get(k) or 0)
    return list(by.values())


def one(mid):
    d = get(f"https://statsapi.mlb.com/api/v1/people/{mid}?hydrate=stats(group=[hitting,pitching],type=[yearByYear])")
    if not d or not d.get("people"): return mid, None
    p = d["people"][0]
    st = {s["group"]["displayName"]: s["splits"] for s in p.get("stats", [])}
    bio = {k: p.get(k) for k in ("fullName", "birthDate", "birthCity", "birthStateProvince", "birthCountry", "height", "weight", "mlbDebutDate", "primaryNumber", "draftYear")}
    bio["bats"] = (p.get("batSide") or {}).get("code"); bio["throws"] = (p.get("pitchHand") or {}).get("code")
    bio["pos"] = (p.get("primaryPosition") or {}).get("abbreviation")
    return mid, {"bio": bio, "hit": agg(st.get("hitting", []), HK), "pit": agg(st.get("pitching", []), PK), "frv": FRV.get(str(mid), {})}


os.makedirs(OUT, exist_ok=True)
ids = sorted({p["mlbId"] for p in POOL})
n = 0
with ThreadPoolExecutor(8) as ex:
    for mid, r in ex.map(one, ids):
        if r: json.dump(r, open(os.path.join(OUT, f"{mid}.json"), "w"), ensure_ascii=False, separators=(",", ":")); n += 1
print("profiles", n, "/", len(ids))
