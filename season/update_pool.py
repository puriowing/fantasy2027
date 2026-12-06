import json, os, statistics, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PF = os.path.join(ROOT, "draft", "players.json")
ADD = os.path.join(ROOT, "data", "pool_additions.json")
TJ = json.load(open(os.path.join(ROOT, "teams_ja.json")))


def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60))


TEAMS = {t["id"]: t["abbreviation"] for t in get("https://statsapi.mlb.com/api/v1/teams?sportId=1")["teams"]}
P = json.load(open(PF))
adds = json.load(open(ADD)) if os.path.exists(ADD) else []
have = {p["mlbId"] for p in P}
med = {c: round(statistics.median(p["ref"] for p in P if c == p["cat"] and not p.get("new")), 1) for c in ("B", "SP", "RP")}
for a in adds:
    if a["mlbId"] in have: continue
    x = get(f"https://statsapi.mlb.com/api/v1/people/{a['mlbId']}")["people"][0]
    c = a["cat"]
    P.append({"id": str(a["mlbId"]), "mlbId": a["mlbId"], "name": x["fullName"], "jp": a.get("jp"), "kana": a.get("kana"),
              "teamId": None, "teamJa": "", "team": "", "cat": c, "pos": x.get("primaryPosition", {}).get("abbreviation", ""),
              "ref": a.get("ref", med[c]), "new": True, **({"elig": a.get("elig", [])} if c == "B" else {})})
    have.add(a["mlbId"])
ids = sorted(have)
cur = {}
for i in range(0, len(ids), 150):
    for x in get("https://statsapi.mlb.com/api/v1/people?personIds=" + ",".join(map(str, ids[i:i + 150])) + "&hydrate=currentTeam")["people"]:
        t = x.get("currentTeam") or {}
        org = t.get("id") if t.get("id") in TEAMS else t.get("parentOrgId") if t.get("parentOrgId") in TEAMS else None
        cur[x["id"]] = org
moved = 0
for p in P:
    org = cur.get(p["mlbId"])
    if org and org != p["teamId"]: moved += 1
    p["teamId"] = org
    p["teamJa"] = TJ.get(str(org), "") if org else "所属未定"
    p["team"] = TEAMS.get(org, "") if org else ""
json.dump(P, open(PF, "w"), ensure_ascii=False, separators=(",", ":"))
print(len(P), "players", moved, "moved", "median", med, "new", sum(1 for p in P if p.get("new")))
