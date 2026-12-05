import json, glob, os, sys, collections, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POOL = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "draft", "players.json")))}
r1 = lambda v: round(v, 1)


def base():
    out = {}
    for r in json.load(open(os.path.join(ROOT, "data", "points_2026.json"))):
        suf = {"打者": "-B", "投手": "-P"}.get(r.get("twoWay"), "")
        pid = f'{r["id"]}{suf}'
        if pid not in POOL: continue
        pit = r["role"] in ("先発", "救援")
        c = {("p_" + k if pit and k in ("strikeOut", "walk") else k): v for k, v in r["counts"].items() if v}
        out[pid] = {"g": r["games"], "gs": r.get("gs"), "ip": r.get("ip"), "c": c, "x_c": {k: v for k, v in r["bonusCounts"].items() if v},
                    "b": r1(r["base"]), "x": r1(r["bonus"]), "d": r1(r.get("defense", 0)), "frv": r.get("frv", 0), "p": r1(r["total"])}
    json.dump({"label": "2026", "players": out}, open(os.path.join(ROOT, "data", "rank_base.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    print("base", len(out))


def season(sdir):
    files = sorted(glob.glob(os.path.join(sdir, "daily", "*.json")))
    if not files: return
    last = os.path.basename(files[-1])[:10]
    w0 = (datetime.date.fromisoformat(last) - datetime.timedelta(days=6)).isoformat()
    logs = collections.defaultdict(list)
    acc = collections.defaultdict(lambda: {"g": 0, "c": collections.Counter(), "x_c": collections.Counter(), "b": 0, "x": 0, "d": 0, "p": 0, "w": 0, "y": 0})
    for f in files:
        d = os.path.basename(f)[:10]
        for k, v in json.load(open(f))["players"].items():
            if k not in POOL: continue
            logs[k].append((d, v))
            a = acc[k]; a["g"] += 1; a["c"].update(v["c"]); a["x_c"].update(v.get("x_c", {}))
            a["b"] += v["b"]; a["x"] += v["x"]; a["d"] += v.get("d", 0); a["p"] += v["p"]
            if d >= w0: a["w"] += v["p"]
            if d == last: a["y"] = v["p"]
    out = {k: {"g": a["g"], "c": dict(a["c"]), "x_c": dict(a["x_c"]), **{f: r1(a[f]) for f in ("b", "x", "d", "p", "w", "y")}} for k, a in acc.items()}
    shards = collections.defaultdict(dict)
    for k, L in logs.items():
        shards[int(POOL[k]["mlbId"]) % 20][k] = {"days": [[d, r1(v["p"])] for d, v in L],
                                                "log": [{"d": d, "p": r1(v["p"]), "c": v["c"], "x_c": v.get("x_c", {}), "def": r1(v.get("d", 0))} for d, v in L[-20:]][::-1]}
    os.makedirs(os.path.join(sdir, "logs"), exist_ok=True)
    for i in range(20):
        json.dump(shards.get(i, {}), open(os.path.join(sdir, "logs", f"{i}.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"label": last[:4], "date": last, "players": out}, open(os.path.join(sdir, "rankings.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    print(sdir, last, len(out))


if __name__ == "__main__":
    if sys.argv[1:] == ["base"]: base()
    else: season(os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season")))
