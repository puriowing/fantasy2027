import json, sys, os, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src, season_start, out = sys.argv[1], sys.argv[2], sys.argv[3]
s = json.load(urllib.request.urlopen(src))["state"] if src.startswith("http") else json.load(open(src))
s = s.get("state", s)
POOL = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}
league = {"league": s["league"], "seasonStart": season_start,
          "luxury": {"base": s.get("cap", 6000), "bonusRef": 300, "bonusRate": 0.2},
          "teams": [{"id": t["id"], "name": t["name"]} for t in s["teams"]],
          "rosters": [{"teamId": p["teamId"], "playerId": p["playerId"], "from": season_start, "to": None, "round": p["round"], "slot": p.get("slot"), "ref": POOL[p["playerId"]]["ref"] if p["playerId"] in POOL else None} for p in s["picks"]]}
json.dump(league, open(out, "w"), ensure_ascii=False, indent=1)
print(len(league["teams"]), "teams", len(league["rosters"]), "players")
