var DraftCore = (function () {
  var SLOTS = { C: 1, "1B": 1, "2B": 1, "3B": 1, SS: 1, OF: 3, DH: 1, SP: 3, RP: 3 };
  var SLOT_ORDER = ["C", "1B", "2B", "3B", "SS", "OF", "DH", "SP", "RP"];
  var CAT_NAME = { B: "野手", SP: "先発", RP: "救援" };
  var SLOT_NAME = { C: "捕手", "1B": "一塁", "2B": "二塁", "3B": "三塁", SS: "遊撃", OF: "外野", DH: "指名打者", SP: "先発", RP: "救援" };

  function newState() {
    return { version: 0, status: "setup", league: "ファンタジーリーグ", teams: [], seconds: 60, slots: SLOTS,
      picks: [], queues: {}, deadline: null, remaining: null, adminKey: "",
      round: 0, sub: 0, pending: [], bids: {}, results: [], cap: 7000, draw: [], swaps: {} };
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
  function taken(s) {
    var t = {}; s.picks.forEach(function (p) { t[p.playerId] = p.teamId; });
    for (var k in (s.swaps || {})) t[s.swaps[k]["in"]] = k;
    return t;
  }
  function swapFrom(now) { var d = new Date(now - 7 * 3600e3); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); }
  function roster(s, teamId) {
    var sw = (s.swaps || {})[teamId];
    return s.picks.filter(function (p) { return p.teamId === teamId; }).map(function (p) {
      return sw && sw.out === p.playerId ? { teamId: teamId, playerId: sw["in"], slot: p.slot, round: p.round, swapIn: true, from: sw.from } : p;
    });
  }
  function autoChoice(s, teamId, pool, poolList) {
    var t = taken(s);
    var fit = function (p) { return openSlots(s, teamId, p).length > 0; };
    var q = (s.queues[teamId] || []).filter(function (id) { return pool[id] && !t[id] && fit(pool[id]); });
    if (q.length) return q[0];
    for (var i = 0; i < poolList.length; i++) {
      var p = poolList[i];
      if (!t[p.id] && fit(p)) return p.id;
    }
    return null;
  }
  var SLOT_LIST = ["C", "1B", "2B", "3B", "SS", "OF", "OF", "OF", "DH", "SP", "SP", "SP", "RP", "RP", "RP"];
  function teamTotal(s, teamId, pool) {
    var t = 0; s.picks.forEach(function (p) { if (p.teamId === teamId && pool[p.playerId]) t += pool[p.playerId].ref; }); return t;
  }
  function capCheck(s, teamId, player, slot, pool, poolList) {
    var c = counts(s, teamId), t = taken(s), reserve = 0;
    c[slot] = (c[slot] || 0) + 1;
    var used = {}; used[player.id] = 1;
    var cheapAll = poolList.filter(function (p) { return !t[p.id] && p.id !== player.id; }).sort(function (x, y) { return x.ref - y.ref; });
    SLOT_ORDER.forEach(function (k) {
      var need = Math.max(0, s.slots[k] - (c[k] || 0));
      for (var i = 0; i < cheapAll.length && need > 0; i++) {
        var p = cheapAll[i];
        if (!used[p.id] && eligSlots(p).indexOf(k) >= 0) { used[p.id] = 1; reserve += p.ref; need--; }
      }
    });
    var total = teamTotal(s, teamId, pool), after = total + player.ref;
    return { ok: true, total: total, after: after, reserve: reserve, cap: s.cap, taxBefore: luxuryTax(total, s.cap), taxAfter: luxuryTax(after, s.cap) };
  }
  function cheapestFit(s, teamId, poolList) {
    var t = taken(s), m = Infinity;
    poolList.forEach(function (p) { if (!t[p.id] && openSlots(s, teamId, p).length && p.ref < m) m = p.ref; });
    return m;
  }
  function anyFeasible(s, teamId, pool, poolList) {
    var t = taken(s);
    for (var i = poolList.length - 1; i >= 0; i--) {
      var p = poolList[i]; if (t[p.id]) continue;
      var o = openSlots(s, teamId, p);
      if (o.length && capCheck(s, teamId, p, o[0], pool, poolList).ok) return true;
    }
    return false;
  }
  var TAX_TIERS = [[500, 0.3], [500, 0.5], [1e9, 0.7]];
  function luxuryTax(total, base) {
    var ex = Math.max(0, total - base), t = 0;
    for (var i = 0; i < TAX_TIERS.length && ex > 0; i++) { var a = Math.min(ex, TAX_TIERS[i][0]); t += a * TAX_TIERS[i][1]; ex -= a; }
    return Math.round(t * 10) / 10;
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
    var entry = { round: s.round, sub: s.sub, items: [] };
    s.draw = [];
    order.forEach(function (pid) {
      var tms = groups[pid], auto = tms.filter(function (t) { return s.bids[t].auto; });
      if (tms.length > 1) {
        var slots = {}; tms.forEach(function (t) { slots[t] = s.bids[t].slot; });
        entry.items.push({ playerId: pid, teams: tms, winner: null, auto: auto });
        s.draw.push({ playerId: pid, teams: tms, slots: slots, auto: auto });
        return;
      }
      var b = s.bids[tms[0]];
      s.picks.push({ no: s.picks.length, round: s.round, sub: s.sub, teamId: tms[0], playerId: pid, slot: b.slot,
        auto: !!b.auto, lottery: false, at: now });
      entry.items.push({ playerId: pid, teams: tms, winner: tms[0], auto: auto });
    });
    s.results.push(entry);
    s.bids = {};
    if (!s.draw.length) advance(s);
  }
  function drawOne(s, pid, now, rnd) {
    var i = -1; s.draw.forEach(function (d, k) { if (d.playerId === pid) i = k; });
    if (i < 0) return "抽選する選手が見つかりません";
    var d = s.draw.splice(i, 1)[0], win = d.teams[Math.floor(rnd() * d.teams.length)];
    s.picks.push({ no: s.picks.length, round: s.round, sub: s.sub, teamId: win, playerId: pid, slot: d.slots[win],
      auto: d.auto.indexOf(win) >= 0, lottery: true, at: now });
    var e = s.results[s.results.length - 1];
    e.items.forEach(function (it) { if (it.playerId === pid) it.winner = win; });
    if (!s.draw.length) advance(s);
    return null;
  }
  function advance(s) {
    var e = s.results[s.results.length - 1], losers = [];
    e.items.forEach(function (it) { it.teams.forEach(function (t) { if (t !== it.winner) losers.push(t); }); });
    if (losers.length) { s.sub++; s.pending = losers; }
    else if (s.round >= rounds(s)) { s.status = "done"; s.pending = []; s.deadline = null; }
    else { s.round++; s.sub = 1; s.pending = allTeams(s); }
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
        if (a.cap) s.cap = Math.max(1000, Math.min(50000, Math.round(+a.cap)));
        if (a.league) s.league = String(a.league).replace(/[<>&"'\u0000-\u001f]/g, "").trim().slice(0, 30) || s.league;
        if (a.newKey !== undefined) s.adminKey = String(a.newKey);
        s.picks = []; s.queues = {}; s.results = []; s.bids = {}; s.draw = []; s.pending = []; s.round = 0; s.sub = 0; s.status = "ready";
        break;
      case "swap":
        if (s.status !== "done") { err = "入れ替えはドラフト終了後にできます"; break; }
        if (!s.teams.some(function (t) { return t.id === a.teamId; })) { err = "チームが見つかりません"; break; }
        if (!s.swaps) s.swaps = {};
        if (s.swaps[a.teamId]) { err = "入れ替えはシーズン中1回までです"; break; }
        var op = s.picks.filter(function (p) { return p.teamId === a.teamId && p.playerId === a.out; })[0];
        if (!op) { err = "外す選手がこのチームにいません"; break; }
        var ip = pool[a["in"]];
        if (!ip) { err = "選手が見つかりません"; break; }
        if (taken(s)[ip.id]) { err = "その選手はほかのチームにいます"; break; }
        if (eligSlots(ip).indexOf(op.slot) < 0) { err = "その選手は" + SLOT_NAME[op.slot] + "の枠に入れられません"; break; }
        s.swaps[a.teamId] = { out: op.playerId, "in": ip.id, slot: op.slot, from: swapFrom(now), at: new Date(now).toISOString() };
        break;
      case "unswap":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        if (!s.swaps || !s.swaps[a.teamId]) { err = "このチームは入れ替えていません"; break; }
        delete s.swaps[a.teamId];
        break;
      case "rename":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        var ln = String(a.league || "").replace(/[<>&"'\u0000-\u001f]/g, "").trim();
        if (!ln || ln.length > 30) { err = "リーグ名は1〜30文字にしてください"; break; }
        s.league = ln;
        break;
      case "start":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        if (s.status !== "ready") { err = "開始できる状態ではありません"; break; }
        s.status = "drafting"; s.round = 1; s.sub = 1; s.pending = allTeams(s); s.bids = {};
        break;
      case "bid":
        if (s.status !== "drafting") { err = "いまは入札できません"; break; }
        if (s.draw.length) { err = "抽選が終わるまでお待ちください"; break; }
        if (a.round !== s.round || a.sub !== s.sub) { err = "入札の回が変わりました。画面を更新します"; break; }
        if (s.pending.indexOf(a.teamId) < 0) { err = "この回は入札の必要がありません"; break; }
        var p = pool[a.playerId];
        if (!p) { err = "選手が見つかりません"; break; }
        if (taken(s)[p.id]) { err = "その選手はすでに指名されています"; break; }
        var open = openSlots(s, a.teamId, p);
        if (!open.length) { err = "この選手を入れられる枠が空いていません"; break; }
        var slot = a.slot && open.indexOf(a.slot) >= 0 ? a.slot : open[0];
        s.bids[a.teamId] = { playerId: p.id, slot: slot };
        break;
      case "unbid":
        if (s.status !== "drafting" || s.pending.indexOf(a.teamId) < 0) { err = "skip"; break; }
        delete s.bids[a.teamId];
        break;
      case "resolve":
        if (s.status !== "drafting") { err = "skip"; break; }
        if (a.round !== s.round || a.sub !== s.sub) { err = "skip"; break; }
        if (s.draw.length) { err = "skip"; break; }
        if (!isAdmin(s, a)) { err = "指名オープンは幹事だけが行えます"; break; }
        if (!a.force && !s.pending.every(function (t) { return s.bids[t]; })) { err = "まだ入札していないチームがあります"; break; }
        resolve(s, now, pool, poolList, rnd);
        break;
      case "draw":
        if (s.status !== "drafting" || !s.draw.length) { err = "skip"; break; }
        if (!isAdmin(s, a)) { err = "抽選は幹事だけが行えます"; break; }
        err = drawOne(s, a.playerId, now, rnd);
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
        s.round = last.round; s.sub = last.sub; s.bids = {}; s.draw = [];
        s.pending = [].concat.apply([], last.items.map(function (i) { return i.teams; }));
        if (s.status === "done") s.status = "drafting";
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
    openSlots: openSlots, eligSlots: eligSlots, taken: taken, roster: roster, swapFrom: swapFrom, capCheck: capCheck, teamTotal: teamTotal, SLOT_LIST: SLOT_LIST, luxuryTax: luxuryTax, BONUS_REF: 300, BONUS_RATE: 0.2 };
})();
if (typeof module !== "undefined") module.exports = DraftCore;
