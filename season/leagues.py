import json, os, re, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDIR = os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season"))
START = os.environ.get("SEASON_START", "2027-03-25")
API = os.environ.get("API_URL") or re.search(r'"(https://script\.google\.com/[^"]+)"', open(os.path.join(ROOT, "draft", "config.js")).read()).group(1)
POOL = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}


def get(q):
    with urllib.request.urlopen(urllib.request.Request(API + q, headers={"User-Agent": "seam-league"}), timeout=60) as r:
        return json.load(r)


def export(lg, ldir):
    s = get("?lg=" + lg)["state"]
    os.makedirs(ldir, exist_ok=True)
    path = os.path.join(ldir, "league.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    league = {"id": lg, "league": s["league"], "seasonStart": old.get("seasonStart", START),
              "luxury": {"base": s.get("cap", 7000), "bonusRef": 300, "bonusRate": 0.2},
              "teams": [{"id": t["id"], "name": t["name"]} for t in s["teams"]],
              "rosters": old.get("rosters") or [{"teamId": p["teamId"], "playerId": p["playerId"], "from": START, "to": None, "round": p["round"], "slot": p.get("slot"),
                                                  "ref": POOL[p["playerId"]]["ref"] if p["playerId"] in POOL else None} for p in s["picks"]]}
    json.dump(league, open(path, "w"), ensure_ascii=False, indent=1)


ok = 0
for L in get("?leagues=1")["leagues"]:
    lg = L["id"]
    ldir = SDIR if lg == "main" else os.path.join(SDIR, "leagues", lg)
    try:
        export(lg, ldir)
        env = dict(os.environ, SEASON_DIR=SDIR, LEAGUE_DIR=ldir)
        subprocess.run([sys.executable, os.path.join(ROOT, "season", "standings.py")], env=env, check=True)
        subprocess.run([sys.executable, os.path.join(ROOT, "season", "highlights.py")], env=env, check=False)
        ok += 1
    except Exception as e:
        print("skip", lg, e)
print("leagues", ok)
