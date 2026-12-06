var PubCore = (function () {
  var SLOT_LIST = ["C", "1B", "2B", "3B", "SS", "OF", "OF", "OF", "DH", "SP", "SP", "SP", "RP", "RP", "RP"];
  var SLOT_NAME = { C: "捕手", "1B": "一塁", "2B": "二塁", "3B": "三塁", SS: "遊撃", OF: "外野", DH: "指名打者", SP: "先発", RP: "救援" };
  var CAP = 7000, TIERS = [[500, 0.3], [500, 0.5], [1e9, 0.7]], BONUS_REF = 300, BONUS_RATE = 0.2;

  function eligSlots(p) { return p.cat !== "B" ? [p.cat] : (p.elig || []).concat(["DH"]); }
  function fits(p, slot) { return eligSlots(p).indexOf(slot) >= 0; }
  function tax(total, cap) {
    var ex = Math.max(0, total - (cap || CAP)), t = 0;
    for (var i = 0; i < TIERS.length && ex > 0; i++) { var a = Math.min(ex, TIERS[i][0]); t += a * TIERS[i][1]; ex -= a; }
    return Math.round(t * 10) / 10;
  }
  function validate(roster, pool) {
    if (!roster || roster.length !== SLOT_LIST.length) return "15人そろっていません";
    var seen = {};
    for (var i = 0; i < SLOT_LIST.length; i++) {
      var id = roster[i], p = pool[id];
      if (!id) return SLOT_NAME[SLOT_LIST[i]] + "の枠が空いています";
      if (!p) return "選手が見つかりません";
      if (seen[id]) return "同じ選手は1回しか入れられません";
      if (!fits(p, SLOT_LIST[i])) return (p.jp || p.kana || p.name) + "は" + SLOT_NAME[SLOT_LIST[i]] + "の枠に入れられません";
      seen[id] = 1;
    }
    return null;
  }
  function refTotal(roster, pool) {
    var t = 0; (roster || []).forEach(function (id) { if (pool[id]) t += pool[id].ref; }); return Math.round(t * 10) / 10;
  }
  function swapFrom(now) {
    var d = new Date(now - 7 * 3600e3); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10);
  }
  function afterSwap(roster, sw) {
    var r = (roster || []).slice(); if (sw && r[sw.slot] === sw.out) r[sw.slot] = sw["in"]; return r;
  }
  function row(id, i, pool, s, pt, extra) {
    var p = pool[id], find = p.ref < BONUS_REF ? BONUS_RATE * Math.max(0, pt - p.ref) : 0;
    var o = { id: id, slot: SLOT_LIST[i], p: Math.round(pt * 10) / 10, find: Math.round(find * 10) / 10, y: s ? s.y || 0 : 0, w: s ? s.w || 0 : 0 };
    for (var k in extra) o[k] = extra[k];
    return o;
  }
  function score(roster, pool, season, sw) {
    var raw = 0, bonus = 0, players = [], gone = null;
    (roster || []).forEach(function (id, i) {
      var p = pool[id]; if (!p) { players.push(null); return; }
      var s = season && season[id], pt = s ? s.p : 0;
      if (sw && sw.slot === i && sw.out === id && pool[sw["in"]]) {
        var si = season && season[sw["in"]];
        var outP = sw.outP != null ? sw.outP : pt, inP = sw.inP != null ? sw.inP : 0;
        gone = row(id, i, pool, null, outP, { out: true, until: sw.from });
        var r = row(sw["in"], i, pool, sw.inP != null ? { y: sw.inY, w: sw.inW } : null, inP, { since: sw.from });
        raw += outP + inP; bonus += gone.find + r.find; players.push(r); return;
      }
      var r0 = row(id, i, pool, s, pt, {}); raw += pt; bonus += r0.find; players.push(r0);
    });
    var ref0 = refTotal(roster, pool), ref1 = sw ? refTotal(afterSwap(roster, sw), pool) : ref0, ref = Math.max(ref0, ref1), tx = tax(ref);
    return { raw: Math.round(raw * 10) / 10, bonus: Math.round(bonus * 10) / 10, tax: tx, ref: ref, ref0: ref0, ref1: ref1,
      total: Math.round((raw + bonus - tx) * 10) / 10, players: players, gone: gone };
  }
  return { SLOT_LIST: SLOT_LIST, SLOT_NAME: SLOT_NAME, CAP: CAP, eligSlots: eligSlots, fits: fits, tax: tax,
    validate: validate, refTotal: refTotal, score: score, swapFrom: swapFrom, afterSwap: afterSwap, BONUS_REF: BONUS_REF, BONUS_RATE: BONUS_RATE };
})();
if (typeof module !== "undefined") module.exports = PubCore;
