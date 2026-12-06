import json, os, io, csv, urllib.request, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDIR = os.environ.get("LEAGUE_DIR") or os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season"))
st = json.load(open(os.path.join(SDIR, "standings.json")))
pdet = json.load(open(os.path.join(SDIR, "players.json")))
DATE = st["lastDate"]


def get(url, as_json=True):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fantasy-league"}), timeout=60) as r:
                b = r.read().decode("utf-8")
                return json.loads(b) if as_json else b
        except Exception:
            if i == 3: raise
            time.sleep(2 + i * 3)


owned = {}
for pid, p in pdet.items():
    if p["to"] is None: owned[int(p["mlbId"])] = owned.get(int(p["mlbId"]), []) + [pid]


def pick(mid, cat):
    ids = owned.get(mid, [])
    for i in ids:
        if pdet[i]["cat"] == cat or (cat == "B" and i.endswith("-B")) or (cat != "B" and i.endswith("-P")): return pdet[i]
    return pdet[ids[0]] if ids else None


def ip(outs):
    return f"{outs // 3}回" + (f"{outs % 3}/3" if outs % 3 else "")


def feat(c, cat):
    if cat in ("SP", "RP") or "out" in c:
        s = []
        if c.get("out"): s.append(ip(c["out"]))
        s.append(f"{c.get('earnedRun', 0)}失点")
        if c.get("p_strikeOut"): s.append(f"{c['p_strikeOut']}奪三振")
        if c.get("win"): s.append("勝利")
        if c.get("save"): s.append("セーブ")
        if c.get("hold"): s.append("ホールド")
        return "・".join(s)
    h = sum(c.get(k, 0) for k in ("single", "double", "triple", "homeRun"))
    s = []
    if c.get("homeRun"): s.append(f"{c['homeRun']}本塁打" if c["homeRun"] > 1 else "本塁打")
    if h: s.append(f"{h}安打")
    if c.get("rbi"): s.append(f"{c['rbi']}打点")
    if c.get("stolenBase"): s.append(f"{c['stolenBase']}盗塁")
    if not s and c.get("walk"): s.append(f"{c['walk']}四球")
    return "・".join(s) or "出場"


scenes = []
try:
    url = ("https://baseballsavant.mlb.com/statcast_search/csv?all=true&hfGT=R%7C&player_type=batter&type=details"
           f"&game_date_gt={DATE}&game_date_lt={DATE}")
    rows = [r for r in csv.DictReader(io.StringIO(get(url, False))) if r.get("events")]
except Exception:
    rows = []
f = lambda v: float(v) if v not in (None, "") else 0.0
for r in rows:
    ev, b, pt = r["events"], int(r["batter"]), int(r["pitcher"])
    dist, ls, rs, inn = f(r.get("hit_distance_sc")), f(r.get("launch_speed")), f(r.get("release_speed")), r.get("inning")
    bp, pp = pick(b, "B"), pick(pt, "SP")
    if bp and ev == "home_run":
        scenes.append({"id": bp["id"], "kind": "hr", "score": dist + ls, "pk": int(r["game_pk"]),
                       "text": f"{inn}回に{int(dist)}フィート・打球速度{ls:.0f}マイルの本塁打", "big": dist >= 440})
    elif bp and ls >= 110 and ev in ("single", "double", "triple"):
        scenes.append({"id": bp["id"], "kind": "hard", "score": ls, "pk": int(r["game_pk"]),
                       "text": f"{inn}回に打球速度{ls:.0f}マイルの{ {'single': '単打', 'double': '二塁打', 'triple': '三塁打'}[ev] }"})
    if pp and ev == "strikeout" and rs >= 99:
        scenes.append({"id": pp["id"], "kind": "k", "score": rs, "pk": int(r["game_pk"]),
                       "text": f"{inn}回に{rs:.1f}マイルの速球で三振を奪う"})
    xba = r.get("estimated_ba_using_speedangle")
    if bp and xba and f(xba) >= 0.7 and ev in ("field_out", "force_out", "double_play", "grounded_into_double_play", "sac_fly", "fielders_choice_out"):
        scenes.append({"id": bp["id"], "kind": "unlucky", "score": f(xba) * 100, "pk": int(r["game_pk"]),
                       "text": f"{inn}回、期待打率{f(xba):.3f}・{ls:.0f}マイルの当たりが好捕され凡退"})

pks = sorted({s["pk"] for s in scenes} | set())
yest = st["yesterday"]
mids = {int(pdet[y["id"]]["mlbId"]) for y in yest if y["id"] in pdet} | {int(pdet[s["id"]]["mlbId"]) for s in scenes}
try:
    sched = get(f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&date={DATE}")
    pks = [g["gamePk"] for d in sched["dates"] for g in d["games"]]
except Exception:
    pks = []


def content(pk):
    try: return get(f"https://statsapi.mlb.com/api/v1/game/{pk}/content")
    except Exception: return {}


clips = {}
with ThreadPoolExecutor(8) as ex:
    for c in ex.map(content, pks):
        for it in ((c.get("highlights") or {}).get("highlights") or {}).get("items") or []:
            ids = {int(k["value"]) for k in it.get("keywordsAll", []) if k.get("type") == "player_id" and k["value"].isdigit()}
            for m in ids & mids:
                mp4 = next((p["url"] for p in it.get("playbacks", []) if p["name"] == "mp4Avc"), None)
                cut = next((x["src"] for x in it.get("image", {}).get("cuts", []) if x.get("width") == 640), None)
                clips.setdefault(m, []).append({"title": it.get("headline") or it.get("title"), "blurb": it.get("blurb"),
                                                "url": f"https://www.mlb.com/video/{it['slug']}" if it.get("slug") else None,
                                                "mp4": mp4, "thumb": cut, "dur": it.get("duration")})

scenes.sort(key=lambda s: -s["score"])
seen, top = set(), []
for s in scenes:
    if (s["id"], s["kind"]) in seen: continue
    seen.add((s["id"], s["kind"])); top.append(s)
top = top[:8]
for s in top:
    p = pdet[s["id"]]; s.update({"name": p["name"], "owner": p["owner"], "teamId": p["teamId"], "cat": p["cat"]})
    cl = clips.get(int(p["mlbId"])) or []
    kw = {"hr": ("home run", "homer", "slam", "blast"), "k": ("strikes out", "strikeout", "fans", "k's", "punches out"), "hard": ("single", "double", "triple", "rbi")}.get(s["kind"])
    s["clip"] = next((c for c in cl if kw and any(k in (c["title"] or "").lower() for k in kw)), None)

summary = []
if yest:
    y = yest[0]
    summary.append(f"昨日の主役は{y['name']}（{y['owner']}）。{feat(y['c'], y['cat'])}で{y['points']:+.1f}点を稼いだ。")
    if len(yest) > 1:
        y2 = yest[1]
        summary.append(f"続いて{y2['name']}（{y2['owner']}）が{feat(y2['c'], y2['cat'])}で{y2['points']:+.1f}点。")
teams = st["teams"]
if teams:
    best = max(teams, key=lambda t: t["yesterday"])
    lead = teams[0]
    s = f"チーム別では{best['name']}が{best['yesterday']:+.1f}点で最多。"
    if best["id"] != lead["id"]:
        s += f"首位{lead['name']}との差は{lead['total'] - best['total']:,.1f}点。"
    else:
        s += f"首位をがっちり守った。"
    summary.append(s)
    moved = [t for t in teams if t["rank"] < t["prevRank"]]
    if moved: summary.append("、".join(f"{t['name']}が{t['prevRank']}位→{t['rank']}位" for t in moved) + "に浮上。")
longest = next((s for s in top if s["kind"] == "hr"), None)
if longest and longest.get("big"): summary.append(f"注目は{longest['name']}の{longest['text'].split('に', 1)[1]}。")
worst = None
for t in teams:
    for p in t["players"]:
        if p["to"] is None and p["yesterday"] < 0 and (worst is None or p["yesterday"] < worst[1]["yesterday"]): worst = (t, p)
if worst and worst[1]["yesterday"] <= -3:
    summary.append(f"一方、{worst[1]['name']}（{worst[0]['name']}）は{worst[1]['yesterday']:+.1f}点と苦しんだ。")

ylist = []
for y in yest:
    p = pdet.get(y["id"])
    cl = (clips.get(int(p["mlbId"])) or [None])[0] if p else None
    ylist.append({**y, "feat": feat(y["c"], y["cat"]), "clip": cl})

out = {"date": DATE, "summary": summary, "scenes": top, "yesterday": ylist}
json.dump(out, open(os.path.join(SDIR, "highlights.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print(DATE, len(rows), "events", len(top), "scenes", sum(1 for s in top if s["clip"]), "clips")
for s in summary: print(s)
