import json, glob, os, sys, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDIR, YEAR = sys.argv[1], sys.argv[2]
PPR = json.load(open(os.path.join(ROOT, "rules.json")))["fielding"]["pointsPerRun"]
FRV = {k: v for k, v in json.load(open(os.path.join(ROOT, "data", f"frv_{YEAR}.json"))).items()}
CAT = {p["id"]: p["cat"] for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}
PIT = {"out", "earnedRun", "p_strikeOut", "p_walk", "hit", "win", "save", "hold", "qualityStart"}
files = sorted(glob.glob(os.path.join(SDIR, "daily", "*.json")))
days = [(f, json.load(open(f))) for f in files]
n = collections.Counter()
for f, d in days:
    for k, v in d["players"].items():
        if k in FRV and CAT.get(k, "B") == "B" and not (set(v["c"]) & PIT): n[k] += 1
for f, d in days:
    for k, v in d["players"].items():
        v["d"] = round(FRV[k] * PPR / n[k], 3) if n.get(k) and k in FRV and CAT.get(k, "B") == "B" and not (set(v["c"]) & PIT) else 0
        v["p"] = round(v["b"] + v["x"] + v["d"], 3)
        if not v["d"]: del v["d"]
    json.dump(d, open(f, "w"), separators=(",", ":"))
print(SDIR, len(days), "days", len(n), "fielders")
