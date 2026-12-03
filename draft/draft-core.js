var DraftCore = (function () {
  var SLOTS = { C: 1, "1B": 1, "2B": 1, "3B": 1, SS: 1, OF: 3, DH: 1, SP: 3, RP: 3 };
  var SLOT_ORDER = ["C", "1B", "2B", "3B", "SS", "OF", "DH", "SP", "RP"];
  var CAT_NAME = { B: "野手", SP: "先発", RP: "救援" };
  var SLOT_NAME = { C: "捕手", "1B": "一塁", "2B": "二塁", "3B": "三塁", SS: "遊撃", OF: "外野", DH: "指名打者", SP: "先発", RP: "救援" };

  function newState() {
    return { version: 0, status: "setup", league: "ファンタジーリーグ", teams: [], seconds: 60, slots: SLOTS,
      picks: [], queues: {}, deadline: null, remaining: null, adminKey: "",
      round: 0, sub: 0, pending: [], bids: {}, results: [] };
  }
  function rounds(s) { var n = 0; for (var k in s.slots) n += s.slots[k]; return n; }
  function totalPicks(s) { return s.teams.length * rounds(s); }
  function counts(s, teamId) {
    var c = {}; for (var k in s.slots) c[k] = 0;
    s.picks.forEach(function (p) { if (p.teamId === teamId) c[p.slot] = (c[p.slot] || 0) + 1; });
    return c;
  }
  function eligSlots(player) {
    if (player.cat !== "B") return [player.cat];
    return (player.elig || []).concat(["DH"]);
  }
  function openSlots(s, teamId, player) {
    var c = counts(s, teamId);
    return eligSlots(player).filter(function (k) { return c[k] < s.slots[k]; });
  }
  function canTake(s, teamId, player) { return openSlots(s, teamId, player).length > 0; }
  function taken(s) { var t = {}; s.picks.forEach(function (p) { t[p.playerId] = p.teamId; }); return t; }
  function autoChoice(s, teamId, pool, poolList) {
    var t = taken(s);
    var q = (s.queues[teamId] || []).filter(function (id) { return pool[id] && !t[id] && canTake(s, teamId, pool[id]); });
    if (q.length) return q[0];
    for (var i = 0; i < poolList.length; i++) {
      var p = poolList[i];
      if (!t[p.id] && canTake(s, teamId, p)) return p.id;
    }
    return null;
  }
  function isAdmin(s, a) { return !s.adminKey || a.key === s.adminKey; }
  function allTeams(s) { return s.teams.map(function (t) { return t.id; }); }

  function resolve(s, now, pool, poolList, rnd) {
    s.pending.forEach(function (tm) {
      if (!s.bids[tm]) {
        var id = autoChoice(s, tm, pool, poolList);
        if (id) s.bids[tm] = { playerId: id, slot: openSlots(s, tm, pool[id])[0], auto: true };
      }
    });
    var groups = {}, order = [];
    s.pending.forEach(function (tm) {
      var b = s.bids[tm]; if (!b) return;
      if (!groups[b.playerId]) { groups[b.playerId] = []; order.push(b.playerId); }
      groups[b.playerId].push(tm);
    });
    var entry = { round: s.round, sub: s.sub, items: [] }, losers = [];
    order.forEach(function (pid) {
      var tms = groups[pid], win = tms.length > 1 ? tms[Math.floor(rnd() * tms.length)] : tms[0];
      var b = s.bids[win];
      s.picks.push({ no: s.picks.length, round: s.round, sub: s.sub, teamId: win, playerId: pid, slot: b.slot,
        auto: !!b.auto, lottery: tms.length > 1, at: now });
      entry.items.push({ playerId: pid, teams: tms, winner: win,
        auto: tms.filter(function (t) { return s.bids[t].auto; }) });
      tms.forEach(function (t) { if (t !== win) losers.push(t); });
    });
    s.results.push(entry);
    s.bids = {};
    if (losers.length) { s.sub++; s.pending = losers; }
    else if (s.round >= rounds(s)) { s.status = "done"; s.pending = []; s.deadline = null; return; }
    else { s.round++; s.sub = 1; s.pending = allTeams(s); }
    s.deadline = now + s.seconds * 1000;
  }

  function apply(s, a, now, poolList, rnd) {
    rnd = rnd || Math.random;
    var pool = {}; poolList.forEach(function (p) { pool[p.id] = p; });
    s = JSON.parse(JSON.stringify(s || newState()));
    var d = newState(); for (var k in d) if (s[k] === undefined) s[k] = d[k];
    s.slots = SLOTS;
    var err = null;
    switch (a.action) {
      case "setup":
        if (s.status !== "setup" && s.status !== "ready") { err = "ドラフト開始後は設定を変えられません"; break; }
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        var names = (a.teams || []).map(function (x) { return String(x).trim(); }).filter(Boolean);
        if (names.length < 2 || names.length > 8) { err = "参加チームは2〜8チームにしてください"; break; }
        s.teams = names.map(function (n, i) { return { id: "t" + (i + 1), name: n }; });
        s.seconds = Math.max(10, Math.min(600, +a.seconds || 60));
        if (a.league) s.league = String(a.league);
        if (a.newKey !== undefined) s.adminKey = String(a.newKey);
        s.picks = []; s.queues = {}; s.results = []; s.bids = {}; s.pending = []; s.round = 0; s.sub = 0; s.status = "ready";
        break;
      case "start":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        if (s.status !== "ready") { err = "開始できる状態ではありません"; break; }
        s.status = "drafting"; s.round = 1; s.sub = 1; s.pending = allTeams(s); s.bids = {};
        s.deadline = now + (s.seconds + 15) * 1000;
        break;
      case "bid":
        if (s.status !== "drafting") { err = "いまは入札できません"; break; }
        if (a.round !== s.round || a.sub !== s.sub) { err = "入札の回が変わりました。画面を更新します"; break; }
        if (s.pending.indexOf(a.teamId) < 0) { err = "この回は入札の必要がありません"; break; }
        var p = pool[a.playerId];
        if (!p) { err = "選手が見つかりません"; break; }
        if (taken(s)[p.id]) { err = "その選手はすでに指名されています"; break; }
        var open = openSlots(s, a.teamId, p);
        if (!open.length) { err = "この選手を入れられる枠が空いていません"; break; }
        s.bids[a.teamId] = { playerId: p.id, slot: a.slot && open.indexOf(a.slot) >= 0 ? a.slot : open[0] };
        if (s.pending.every(function (t) { return s.bids[t]; })) resolve(s, now, pool, poolList, rnd);
        break;
      case "resolve":
        if (s.status !== "drafting") { err = "skip"; break; }
        if (a.round !== s.round || a.sub !== s.sub) { err = "skip"; break; }
        if (now < s.deadline - 500) { err = "まだ持ち時間が残っています"; break; }
        resolve(s, now, pool, poolList, rnd);
        break;
      case "queue":
        if (!s.teams.some(function (t) { return t.id === a.teamId; })) { err = "チームが見つかりません"; break; }
        s.queues[a.teamId] = (a.list || []).filter(function (id) { return pool[id]; }).slice(0, 50);
        break;
      case "pause":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        if (s.status !== "drafting") { err = "進行中ではありません"; break; }
        s.status = "paused"; s.remaining = Math.max(0, s.deadline - now); s.deadline = null;
        break;
      case "resume":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        if (s.status !== "paused") { err = "一時停止中ではありません"; break; }
        s.status = "drafting"; s.deadline = now + Math.max(s.remaining || 0, 15000); s.remaining = null;
        break;
      case "undo":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        var last = s.results.pop();
        if (!last) { err = "取り消す開票がありません"; break; }
        s.picks = s.picks.filter(function (p) { return !(p.round === last.round && p.sub === last.sub); });
        s.round = last.round; s.sub = last.sub; s.bids = {};
        s.pending = [].concat.apply([], last.items.map(function (i) { return i.teams; }));
        if (s.status === "done" || s.status === "drafting") { s.status = "drafting"; s.deadline = now + s.seconds * 1000; }
        break;
      case "reset":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        var key = s.adminKey; s = newState(); s.adminKey = key;
        break;
      default:
        err = "不明な操作です";
    }
    if (err) return { error: err };
    s.version++;
    return { state: s };
  }
  function publicState(s) {
    var o = JSON.parse(JSON.stringify(s)); o.hasKey = !!o.adminKey; delete o.adminKey;
    var b = {}; for (var k in o.bids) b[k] = true; o.bids = b;
    return o;
  }
  return { newState: newState, apply: apply, publicState: publicState, counts: counts, totalPicks: totalPicks,
    rounds: rounds, SLOTS: SLOTS, SLOT_ORDER: SLOT_ORDER, CAT_NAME: CAT_NAME, SLOT_NAME: SLOT_NAME,
    openSlots: openSlots, eligSlots: eligSlots, taken: taken };
})();
if (typeof module !== "undefined") module.exports = DraftCore;
