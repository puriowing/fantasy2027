import json, os, sys, csv, io, time, datetime, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = json.load(open(os.path.join(ROOT, "rules.json")))
BAT, PIT, SB = R["batting"], R["pitching"], R["statcastBonus"]
POOL = json.load(open(os.path.join(ROOT, "draft", "players.json")))
CAT = {}
TWO_WAY = set()
for p in POOL:
    if "-" in p["id"]: TWO_WAY.add(p["mlbId"])
    else: CAT[p["mlbId"]] = p["cat"]
OUT_DIR = os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season"))
HITS = {"single", "double", "triple", "home_run"}
NOT_OUT = HITS | {"field_error", "sac_bunt", "catcher_interf", "walk", "hit_by_pitch", "intent_walk", "strikeout",
                  "strikeout_double_play", "truncated_pa", ""}


def get(url, as_json=True):
    for i in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=120).read()
            return json.loads(raw) if as_json else raw.decode("utf-8-sig")
        except Exception:
            time.sleep(3 * (i + 1))
    raise RuntimeError(url)


def games_on(date):
    d = get(f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&date={date}&gameType=R")
    out = []
    for dd in d.get("dates", []):
        for g in dd["games"]:
            if g["status"]["detailedState"] in ("Final", "Game Over", "Completed Early") and g.get("officialDate") == date:
                out.append(g["gamePk"])
    return out


def batting_counts(st):
    hr, d2, d3 = st.get("homeRuns", 0), st.get("doubles", 0), st.get("triples", 0)
    return {"single": st.get("hits", 0) - d2 - d3 - hr, "double": d2, "triple": d3, "homeRun": hr,
            "run": st.get("runs", 0), "rbi": st.get("rbi", 0), "walk": st.get("baseOnBalls", 0),
            "hitByPitch": st.get("hitByPitch", 0), "stolenBase": st.get("stolenBases", 0),
            "caughtStealing": st.get("caughtStealing", 0), "strikeOut": st.get("strikeOuts", 0)}


def pitching_counts(st):
    qs = 1 if st.get("gamesStarted") == 1 and st.get("outs", 0) >= 18 and st.get("earnedRuns", 0) <= 3 else 0
    return {"out": st.get("outs", 0), "strikeOut": st.get("strikeOuts", 0), "win": st.get("wins", 0),
            "save": st.get("saves", 0), "hold": st.get("holds", 0), "blownSave": st.get("blownSaves", 0),
            "qualityStart": qs, "earnedRun": st.get("earnedRuns", 0), "hit": st.get("hits", 0),
            "walk": st.get("baseOnBalls", 0), "hitBatsman": st.get("hitBatsmen", 0)}


def statcast_live(date):
    url = ("https://baseballsavant.mlb.com/statcast_search/csv?all=true&hfGT=R%7C&player_type=batter&type=details"
           f"&game_date_gt={date}&game_date_lt={date}")
    rows = csv.DictReader(io.StringIO(get(url, as_json=False)))
    return [r for r in rows if r.get("events")]


def compute_day(date, events=None):
    pks = games_on(date)
    with ThreadPoolExecutor(10) as ex:
        boxes = list(ex.map(lambda pk: (pk, get(f"https://statsapi.mlb.com/api/v1/game/{pk}/boxscore")), pks))
    if events is None:
        events = statcast_live(date) if pks else []
    players, skip_games = {}, set()

    def add(key, kind, counts, rules):
        p = players.setdefault(key, {"b": 0, "x": 0, "c": {}, "x_c": {}})
        for k, v in counts.items():
            if v:
                p["c"][k if kind == "bat" or k not in BAT else "p_" + k] = p["c"].get(k if kind == "bat" or k not in BAT else "p_" + k, 0) + v
                p["b"] += v * rules[k]

    for pk, box in boxes:
        for side in ("home", "away"):
            for pl in box["teams"][side]["players"].values():
                mid, st = pl["person"]["id"], pl.get("stats", {})
                cat = CAT.get(mid)
                bat, pit = st.get("batting") or {}, st.get("pitching") or {}
                if any(bat.get(k) for k in ("plateAppearances", "runs", "stolenBases", "caughtStealing")) and cat not in ("SP", "RP"):
                    add(f"{mid}-B" if mid in TWO_WAY else str(mid), "bat", batting_counts(bat), BAT)
                if pit.get("battersFaced") and (cat != "B" or mid in TWO_WAY):
                    if cat == "RP" and pit.get("gamesStarted") == 1:
                        skip_games.add((mid, pk))
                        continue
                    add(f"{mid}-P" if mid in TWO_WAY else str(mid), "pit", pitching_counts(pit), PIT)

    def bonus(mid, side, kind, pk):
        if side == "P" and (mid, pk) in skip_games: return
        cat = CAT.get(mid)
        if side == "B" and cat in ("SP", "RP"): return
        if side == "P" and cat == "B" and mid not in TWO_WAY: return
        key = f"{mid}-{side}" if mid in TWO_WAY else str(mid)
        p = players.setdefault(key, {"b": 0, "x": 0, "c": {}, "x_c": {}})
        p["x_c"][kind] = p["x_c"].get(kind, 0) + 1
        p["x"] += SB[kind]["points"]

    for e in events:
        ev, b, pt, pk = e["events"], int(e["batter"]), int(e["pitcher"]), int(e["game_pk"])
        ls = float(e.get("launch_speed") or 0); dist = float(e.get("hit_distance_sc") or 0); rs = float(e.get("release_speed") or 0)
        xba = e.get("estimated_ba_using_speedangle")
        if ev == "home_run" and dist >= SB["longHomeRun"]["minDistanceFt"]: bonus(b, "B", "longHomeRun", pk)
        if ev in HITS and ls >= SB["hardHit"]["minExitVeloMph"]: bonus(b, "B", "hardHit", pk)
        if ev == "single" and e.get("hit_location") in ("1", "2", "3", "4", "5", "6"): bonus(b, "B", "infieldSingle", pk)
        if ev == "strikeout" and rs >= SB["highHeatStrikeout"]["minPitchMph"]: bonus(pt, "P", "highHeatStrikeout", pk)
        if xba:
            x = float(xba)
            if ev not in NOT_OUT and x >= SB["unluckyOut"]["minXBA"]: bonus(b, "B", "unluckyOut", pk)
            if ev in HITS - {"home_run"} and x < SB["unluckyHitAllowed"]["maxXBA"]: bonus(pt, "P", "unluckyHitAllowed", pk)

    for p in players.values():
        p["b"] = round(p["b"], 2); p["x"] = round(p["x"], 2); p["p"] = round(p["b"] + p["x"], 2)
        if not p["x_c"]: del p["x_c"]
    out = {"date": date, "games": len(pks), "players": players}
    if not pks: return out
    os.makedirs(os.path.join(OUT_DIR, "daily"), exist_ok=True)
    json.dump(out, open(os.path.join(OUT_DIR, "daily", f"{date}.json"), "w"), separators=(",", ":"))
    return out


def apply_defense(latest):
    sys.path.insert(0, ROOT)
    from fetch_frv import frv
    try:
        cur = frv(latest[:4])
    except Exception as e:
        print("frv skipped", e); return
    ppr = R["fielding"]["pointsPerRun"]
    led_p = os.path.join(OUT_DIR, "defense.json")
    led = json.load(open(led_p)) if os.path.exists(led_p) else {}
    led.pop(latest, None)
    done = {}
    for day in led.values():
        for k, v in day.items(): done[k] = done.get(k, 0) + v
    f = os.path.join(OUT_DIR, "daily", f"{latest}.json")
    if os.path.exists(f):
        players = json.load(open(f))["players"]
        today = {}
        for k, v in players.items():
            if "-" in k or CAT.get(int(k), "B") != "B" or not k.isdigit(): continue
            if set(v["c"]) & {"out", "earnedRun", "p_strikeOut", "p_walk", "hit", "win", "save", "hold"}: continue
            dd = round(cur.get(int(k), 0) * ppr - done.get(k, 0), 2)
            if dd: today[k] = dd
        led[latest] = today
    json.dump(led, open(led_p, "w"), separators=(",", ":"))
    for day, m in led.items():
        f = os.path.join(OUT_DIR, "daily", f"{day}.json")
        if not os.path.exists(f): continue
        o = json.load(open(f))
        for k, v in o["players"].items():
            v["d"] = m.get(k, 0); v["p"] = round(v["b"] + v["x"] + v["d"], 2)
            if not v["d"]: del v["d"]
        json.dump(o, open(f, "w"), separators=(",", ":"))
    print("defense", latest, len(led.get(latest, {})), "players")


def dates(a, b):
    d, e = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
    while d <= e:
        yield d.isoformat(); d += datetime.timedelta(days=1)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-7))).date()
        targets = [(today - datetime.timedelta(days=i)).isoformat() for i in (3, 2, 1)]
    else:
        targets = list(dates(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else sys.argv[1]))
    for d in targets:
        r = compute_day(d)
        print(d, r["games"], "games", len(r["players"]), "players", flush=True)
    apply_defense(targets[-1])
