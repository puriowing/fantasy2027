import json, os, sys, glob, datetime, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDIR = os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season"))
LDIR = os.environ.get("LEAGUE_DIR", SDIR)
league = json.load(open(os.path.join(LDIR, "league.json")))
POOL = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}
for _pid, _v in league.get("players", {}).items():
    POOL[_pid] = {"id": _pid, "name": _v["en"], "kana": _v["name"], "teamId": _v["teamId"], "cat": _v["cat"]}

days = {}
for f in sorted(glob.glob(os.path.join(SDIR, "daily", "*.json"))):
    d = json.load(open(f))
    if d["games"]: days[d["date"]] = d["players"]
dates = sorted(d for d in days if d >= league["seasonStart"])


def on_roster(r, d):
    return r["from"] <= d and (r["to"] is None or d <= r["to"])


tname = {t["id"]: t["name"] for t in league["teams"]}
team_day = {t["id"]: {} for t in league["teams"]}
pl_tot = collections.defaultdict(lambda: {"p": 0, "b": 0, "x": 0, "d": 0, "c": collections.Counter(), "x_c": collections.Counter(), "days": {}})
for d in dates:
    for r in league["rosters"]:
        if not on_roster(r, d): continue
        pts = days[d].get(r["playerId"])
        team_day[r["teamId"]][d] = team_day[r["teamId"]].get(d, 0) + (pts["p"] if pts else 0)
        if pts:
            t = pl_tot[(r["teamId"], r["playerId"])]
            t["p"] += pts["p"]; t["b"] += pts["b"]; t["x"] += pts["x"]; t["d"] += pts.get("d", 0)
            t["c"].update(pts["c"]); t["x_c"].update(pts.get("x_c", {})); t["days"][d] = pts["p"]

last = dates[-1] if dates else None
prev = dates[-2] if len(dates) > 1 else None
week_start = (datetime.date.fromisoformat(last) - datetime.timedelta(days=6)).isoformat() if last else None
month = last[:7] if last else None


def total(tid, upto=None, frm=None):
    return round(sum(v for d, v in team_day[tid].items() if (upto is None or d <= upto) and (frm is None or d >= frm)), 1)


LUX = league.get("luxury")
TIERS = [(500, .3), (500, .5), (10**9, .7)]


def lux_tax(t, base):
    ex, out = max(0, t - base), 0
    for w, r in TIERS:
        a = min(ex, w); out += a * r; ex -= a
        if ex <= 0: break
    return round(out, 1)


def team_tax(tid):
    if not LUX: return 0
    mine = [r for r in league["rosters"] if r["teamId"] == tid and r.get("ref") is not None]
    first = sum(r["ref"] for r in mine if not r.get("swapIn"))
    now = sum(r["ref"] for r in mine if r["to"] is None)
    return lux_tax(max(first, now), LUX["base"])


def player_find(tid, r, upto=None):
    ref = r.get("ref")
    if not LUX or ref is None or ref >= LUX.get("bonusRef", 300): return 0
    t = pl_tot.get((tid, r["playerId"]))
    if not t: return 0
    cum = sum(v for d, v in t["days"].items() if upto is None or d <= upto)
    return LUX.get("bonusRate", 0.2) * max(0, cum - ref)


def team_find(tid, upto=None):
    return round(sum(player_find(tid, r, upto) for r in league["rosters"] if r["teamId"] == tid), 1)


def net(tid, upto=None):
    return round(total(tid, upto) - team_tax(tid) + team_find(tid, upto), 1)


def months():
    return sorted({d[:7] for d in dates})


rank_now = sorted(tname, key=lambda t: -net(t))
rank_prev = sorted(tname, key=lambda t: -net(t, prev)) if prev else rank_now
teams = []
for tid in rank_now:
    players = []
    for r in league["rosters"]:
        if r["teamId"] != tid: continue
        t = pl_tot.get((tid, r["playerId"]))
        p = POOL.get(r["playerId"], {"name": r["playerId"], "cat": "?"})
        players.append({"id": r["playerId"], "name": p.get("jp") or p.get("kana") or p["name"], "en": p["name"], "teamId": p.get("teamId"), "cat": p["cat"], "pos": p.get("pos"),
                        "team": p.get("team", ""), "round": r.get("round"), "slot": r.get("slot"), "from": r["from"], "to": r["to"],
                        "total": round(t["p"], 1) if t else 0, "base": round(t["b"], 1) if t else 0, "bonus": round(t["x"], 1) if t else 0, "defense": round(t["d"], 1) if t else 0,
                        "c": dict(t["c"]) if t else {}, "x_c": dict(t["x_c"]) if t else {},
                        "yesterday": round(t["days"].get(last, 0), 1) if t else 0,
                        "byMonth": {m: round(sum(v for d, v in t["days"].items() if d.startswith(m)), 1) for m in sorted({d[:7] for d in t["days"]})} if t else {},
                        "week": round(sum(v for d, v in t["days"].items() if d >= week_start), 1) if t else 0,
                        "ref": r.get("ref"), "find": round(player_find(tid, r), 1)})
    SO = ["C", "1B", "2B", "3B", "SS", "OF", "DH", "SP", "RP"]
    players.sort(key=lambda x: (SO.index(x["slot"]) if x.get("slot") in SO else 9, -x["total"]))
    teams.append({"id": tid, "name": tname[tid], "total": net(tid), "raw": total(tid), "luxTax": team_tax(tid), "findBonus": team_find(tid),
                  "refTotal": round(sum(r.get("ref") or 0 for r in league["rosters"] if r["teamId"] == tid and r["to"] is None), 1), "rank": rank_now.index(tid) + 1,
                  "prevRank": rank_prev.index(tid) + 1, "yesterday": round(team_day[tid].get(last, 0), 1),
                  "week": total(tid, frm=week_start), "month": total(tid, frm=month + "-01") if month else 0,
                  "byMonth": {m: total(tid, upto=m + "-31", frm=m + "-01") for m in months()}, "players": players})

series = {"dates": dates, "teams": {tid: [] for tid in tname}}
for tid in tname:
    c = 0
    for d in dates:
        c += team_day[tid].get(d, 0); series["teams"][tid].append(round(c - team_tax(tid) + team_find(tid, d), 1))

series["ranks"] = {tid: [] for tid in tname}
for i in range(len(dates)):
    order = sorted(tname, key=lambda t: -series["teams"][t][i])
    for tid in tname: series["ranks"][tid].append(order.index(tid) + 1)

monthly = []
for m in months():
    best = max(tname, key=lambda t: total(t, upto=m + "-31", frm=m + "-01"))
    monthly.append({"month": m, "teamId": best, "points": total(best, upto=m + "-31", frm=m + "-01"), "done": m != month})

owner = {}
for r in league["rosters"]:
    owner.setdefault(r["playerId"], []).append(r)


def mvp(frm, to, n=5):
    acc = collections.Counter()
    for d in dates:
        if not (frm <= d <= to): continue
        for pid, v in days[d].items():
            if pid in POOL: acc[pid] += v["p"]
    out = []
    for pid, v in acc.most_common(n):
        o = [r for r in owner.get(pid, []) if on_roster(r, to)]
        p = POOL[pid]
        out.append({"id": pid, "name": p.get("jp") or p.get("kana") or p["name"], "teamId": p.get("teamId"), "cat": p["cat"], "points": round(v, 1),
                    "owner": tname[o[0]["teamId"]] if o else None})
    return out


weeks = []
if dates:
    d0 = datetime.date.fromisoformat(dates[0]); d0 -= datetime.timedelta(days=d0.weekday())
    while d0.isoformat() <= last:
        e = d0 + datetime.timedelta(days=6)
        top = mvp(d0.isoformat(), e.isoformat(), 1)
        if top: weeks.append({"from": d0.isoformat(), "to": e.isoformat(), **top[0]})
        d0 += datetime.timedelta(days=7)

yest = []
if last:
    for pid, v in sorted(days[last].items(), key=lambda x: -x[1]["p"]):
        o = [r for r in owner.get(pid, []) if on_roster(r, last)]
        if not o: continue
        p = POOL[pid]
        yest.append({"id": pid, "name": p.get("jp") or p.get("kana") or p["name"], "teamId": p.get("teamId"), "cat": p["cat"], "points": v["p"], "c": v["c"],
                     "x_c": v.get("x_c", {}), "owner": tname[o[0]["teamId"]]})
        if len(yest) >= 8: break


pdet = {}
for tm in teams:
    for pl in tm["players"]:
        t = pl_tot.get((tm["id"], pl["id"]))
        P = POOL.get(pl["id"], {})
        ds = sorted(t["days"]) if t else []
        pdet[pl["id"]] = {**{k: pl[k] for k in ("id", "name", "en", "teamId", "cat", "slot", "round", "from", "to", "total", "base", "bonus", "defense", "c", "x_c", "ref", "find", "byMonth", "week", "yesterday")},
                          "mlbId": P.get("mlbId") or pl["id"].split("-")[0], "teamJa": P.get("teamJa"), "elig": P.get("elig"),
                          "owner": tm["name"], "ownerId": tm["id"],
                          "days": [[d, round(t["days"][d], 1)] for d in ds],
                          "log": [{"d": d, "p": days[d][pl["id"]]["p"], "c": days[d][pl["id"]]["c"], "x_c": days[d][pl["id"]].get("x_c", {}), "def": days[d][pl["id"]].get("d", 0)} for d in ds[-15:]][::-1]}
json.dump(pdet, open(os.path.join(LDIR, "players.json"), "w"), ensure_ascii=False, separators=(",", ":"))

out = {"league": league["league"], "updated": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
       "lastDate": last, "weekFrom": week_start, "month": month, "rules": json.load(open(os.path.join(ROOT, "rules.json"))),
       "teams": teams, "series": series, "monthly": monthly, "weeks": weeks, "yesterday": yest,
       "weekTop": mvp(week_start, last, 5) if last else [], "oldTotals": league.get("oldTotals"), "luxury": LUX}
json.dump(out, open(os.path.join(LDIR, "standings.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print(last, [(t["name"], t["total"]) for t in teams])
