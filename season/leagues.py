import datetime, json, os, re, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDIR = os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season"))
START = os.environ.get("SEASON_START", "2027-03-24")
API = os.environ.get("API_URL") or re.search(r'"(https://script\.google\.com/[^"]+)"', open(os.path.join(ROOT, "draft", "config.js")).read()).group(1)
POOL = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}


def get(q):
    with urllib.request.urlopen(urllib.request.Request(API + q, headers={"User-Agent": "seam-league"}), timeout=60) as r:
        return json.load(r)


def day_before(d):
    return (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()


def export(lg, ldir, s=None):
    s = s or get("?lg=" + lg)["state"]
    os.makedirs(ldir, exist_ok=True)
    path = os.path.join(ldir, "league.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    start = old.get("seasonStart", START)
    ref = lambda i: POOL[i]["ref"] if i in POOL else None
    rosters = []
    for p in s["picks"]:
        sw = (s.get("swaps") or {}).get(p["teamId"])
        base = {"teamId": p["teamId"], "playerId": p["playerId"], "from": start, "to": None, "round": p["round"], "slot": p.get("slot"), "ref": ref(p["playerId"])}
        if sw and sw["out"] == p["playerId"]:
            base["to"] = day_before(sw["from"])
            rosters.append(base)
            rosters.append({"teamId": p["teamId"], "playerId": sw["in"], "from": max(sw["from"], start), "to": None, "round": p["round"], "slot": p.get("slot"), "ref": ref(sw["in"]), "swapIn": True})
        else:
            rosters.append(base)
    league = {"id": lg, "league": s["league"], "seasonStart": start,
              "luxury": {"base": s.get("cap", 7000), "bonusRef": 300, "bonusRate": 0.2},
              "teams": [{"id": t["id"], "name": t["name"]} for t in s["teams"]], "rosters": rosters}
    json.dump(league, open(path, "w"), ensure_ascii=False, indent=1)


if len(sys.argv) == 4 and sys.argv[1] == "--test":
    export("test", sys.argv[3], json.load(open(sys.argv[2]))["state"]); raise SystemExit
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
