import datetime, glob, json, os, re, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDIR = os.environ.get("SEASON_DIR", os.path.join(ROOT, "data", "season"))
S = json.load(open(os.path.join(ROOT, "rules.json")))["season"]
API = os.environ.get("API_URL") or re.search(r'"(https://script\.google\.com/[^"]+)"', open(os.path.join(ROOT, "draft", "config.js")).read()).group(1)
lock = datetime.datetime.fromisoformat(S["entryLock"].replace("Z", "+00:00"))
if datetime.datetime.now(datetime.timezone.utc) < lock and not os.environ.get("PUB_FORCE"):
    print("pub: before lock"); raise SystemExit
if os.environ.get("PUB_SRC"):
    data = json.load(open(os.environ["PUB_SRC"]))
else:
    with urllib.request.urlopen(urllib.request.Request(API + "?pub=1", headers={"User-Agent": "seam-pub"}), timeout=120) as r:
        data = json.load(r)
days = {}
for f in sorted(glob.glob(os.path.join(SDIR, "daily", "*.json"))):
    d = json.load(open(f))
    if d.get("games"): days[d["date"]] = d["players"]
ds = sorted(days)
last = ds[-1] if ds else None
w0 = (datetime.date.fromisoformat(last) - datetime.timedelta(days=6)).isoformat() if last else None
pt = lambda pid, ok: round(sum(days[d][pid]["p"] for d in ds if pid in days[d] and ok(d)), 2)
for e in data["entries"]:
    sw = e.get("swap")
    if not sw: continue
    f = sw["from"]
    sw["outP"] = pt(sw["out"], lambda d: d < f)
    sw["inP"] = pt(sw["in"], lambda d: d >= f)
    sw["inY"] = round(days[last].get(sw["in"], {}).get("p", 0), 2) if last and last >= f else 0
    sw["inW"] = pt(sw["in"], lambda d: d >= f and d >= w0) if last else 0
os.makedirs(SDIR, exist_ok=True)
out = {"entries": data["entries"], "lock": S["entryLock"], "snapshot": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "date": last}
json.dump(out, open(os.path.join(SDIR, "pub_entries.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print("pub", len(data["entries"]), "entries", sum(1 for e in data["entries"] if e.get("swap")), "swaps")
