var DraftCore = (function () {
  var SLOTS = { C: 1, "1B": 1, "2B": 1, "3B": 1, SS: 1, OF: 3, DH: 1, SP: 3, RP: 3 };
  var SLOT_ORDER = ["C", "1B", "2B", "3B", "SS", "OF", "DH", "SP", "RP"];
  var CAT_NAME = { B: "野手", SP: "先発", RP: "救援" };
  var SLOT_NAME = { C: "捕手", "1B": "一塁", "2B": "二塁", "3B": "三塁", SS: "遊撃", OF: "外野", DH: "指名打者", SP: "先発", RP: "救援" };

  function newState() {
    return { version: 0, status: "setup", league: "ファンタジーリーグ", teams: [], order: [], seconds: 60,
      slots: SLOTS, picks: [], queues: {}, deadline: null, remaining: null, adminKey: "" };
  }
  function rounds(s) { var n = 0; for (var k in s.slots) n += s.slots[k]; return n; }
  function totalPicks(s) { return s.teams.length * rounds(s); }
  function turnTeam(s, no) {
    var n = s.order.length; if (!n) return null;
    var r = Math.floor(no / n), i = no % n;
    return r % 2 === 0 ? s.order[i] : s.order[n - 1 - i];
  }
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
  function shuffle(a, rnd) {
    a = a.slice();
    for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(rnd() * (i + 1)); var x = a[i]; a[i] = a[j]; a[j] = x; }
    return a;
  }
  function doPick(s, teamId, playerId, slot, now, auto) {
    var no = s.picks.length;
    s.picks.push({ no: no, round: Math.floor(no / s.teams.length) + 1, teamId: teamId, playerId: playerId, slot: slot, auto: !!auto, at: now });
    if (s.picks.length >= totalPicks(s)) { s.status = "done"; s.deadline = null; }
    else s.deadline = now + s.seconds * 1000;
  }
  function isAdmin(s, a) { return !s.adminKey || a.key === s.adminKey; }

  function apply(s, a, now, poolList, rnd) {
    rnd = rnd || Math.random;
    var pool = {}; poolList.forEach(function (p) { pool[p.id] = p; });
    s = JSON.parse(JSON.stringify(s || newState()));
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
        s.order = []; s.picks = []; s.queues = {}; s.status = "ready";
        break;
      case "start":
        if (!isAdmin(s, a)) { err = "幹事キーが違います"; break; }
        if (s.status !== "ready") { err = "開始できる状態ではありません"; break; }
        s.order = shuffle(s.teams.map(function (t) { return t.id; }), rnd);
        s.status = "drafting"; s.deadline = now + (s.seconds + 15) * 1000;
        break;
      case "pick":
        if (s.status !== "drafting") { err = "いまは指名できません"; break; }
        if (a.pickNo !== s.picks.length) { err = "ほかの指名が先に入りました。画面を更新します"; break; }
        if (turnTeam(s, s.picks.length) !== a.teamId) { err = "あなたの番ではありません"; break; }
        var p = pool[a.playerId];
        if (!p) { err = "選手が見つかりません"; break; }
        if (taken(s)[p.id]) { err = "その選手はすでに指名されています"; break; }
        var open = openSlots(s, a.teamId, p);
        if (!open.length) { err = "この選手を入れられる枠が空いていません"; break; }
        var slot = a.slot && open.indexOf(a.slot) >= 0 ? a.slot : open[0];
        doPick(s, a.teamId, p.id, slot, now, false);
        break;
      case "autopick":
        if (s.status !== "drafting") { err = "いまは指名できません"; break; }
        if (a.pickNo !== s.picks.length) { err = "skip"; break; }
        if (now < s.deadline - 500) { err = "まだ持ち時間が残っています"; break; }
        var tm = turnTeam(s, s.picks.length), id = autoChoice(s, tm, pool, poolList);
        if (!id) { err = "指名できる選手がいません"; break; }
        doPick(s, tm, id, openSlots(s, tm, pool[id])[0], now, true);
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
        if (!s.picks.length) { err = "取り消す指名がありません"; break; }
        s.picks.pop();
        if (s.status === "done") s.status = "drafting";
        if (s.status === "drafting") s.deadline = now + s.seconds * 1000;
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
    var o = JSON.parse(JSON.stringify(s)); o.hasKey = !!o.adminKey; delete o.adminKey; return o;
  }
  return { newState: newState, apply: apply, publicState: publicState, turnTeam: turnTeam, counts: counts,
    totalPicks: totalPicks, rounds: rounds, SLOTS: SLOTS, SLOT_ORDER: SLOT_ORDER, CAT_NAME: CAT_NAME, SLOT_NAME: SLOT_NAME,
    openSlots: openSlots, eligSlots: eligSlots };
})();
if (typeof module !== "undefined") module.exports = DraftCore;
