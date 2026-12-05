import csv, io, json, sys, urllib.request


def frv(year):
    url = ("https://baseballsavant.mlb.com/leaderboard/fielding-run-value?gameType=Regular"
           f"&seasonStart={year}&seasonEnd={year}&type=fielder&position=&minInnings=0&minResults=1&csv=true")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fantasy-league"}), timeout=60) as r:
        rows = csv.DictReader(io.StringIO(r.read().decode("utf-8-sig")))
        return {int(x["id"]): round(float(x["total_runs"] or 0), 2) for x in rows}


if __name__ == "__main__":
    for y in sys.argv[1:] or ["2025", "2026"]:
        d = frv(y)
        json.dump(d, open(f"data/frv_{y}.json", "w"))
        print(y, len(d), max(d.values()), min(d.values()))
