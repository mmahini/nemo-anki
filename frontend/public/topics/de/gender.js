/* Interactive parts of the "der / die / das" topic, shared by the fa and en
 * pages. German data lives here once; each page sets window.TOPIC with:
 *   mean {word: meaning}, why {word: explanation for the guessing game},
 *   level {3,2,1: reliability label}, ui {…labels}
 * Genders: m = der, f = die, n = das. Levels: 3 almost always, 2 usually,
 * 1 often (a tendency, not a rule).
 */
(function () {
  var T = window.TOPIC;
  var ART = { m: "der", f: "die", n: "das" };
  var GCLS = { m: "gM", f: "gF", n: "gN" };
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function word(g, w) {
    return '<span class="de"><b class="' + GCLS[g] + '">' + ART[g] + "</b> " + esc(w) + "</span>";
  }
  function withMean(g, w) {
    var m = T.mean[w];
    return word(g, w) + (m ? ' <span class="mean">' + esc(m) + "</span>" : "");
  }
  function dots(l) { return '<span class="lvl" aria-hidden="true">' + "●●●".slice(0, l) + "○○○".slice(0, 3 - l) + "</span>"; }

  // [ending, gender, level, examples, exceptions [gender, word]]
  var ENDINGS = [
    ["-ung", "f", 3, ["Zeitung", "Wohnung", "Meinung"], []],
    ["-heit", "f", 3, ["Freiheit", "Gesundheit", "Kindheit"], []],
    ["-keit", "f", 3, ["Möglichkeit", "Freundlichkeit"], []],
    ["-schaft", "f", 3, ["Freundschaft", "Mannschaft", "Wissenschaft"], []],
    ["-ion", "f", 3, ["Information", "Nation", "Religion"], [["n", "Stadion"], ["m", "Spion"]]],
    ["-tät", "f", 3, ["Universität", "Qualität"], []],
    ["-enz", "f", 3, ["Konferenz", "Existenz"], []],
    ["-ei", "f", 2, ["Bäckerei", "Polizei", "Türkei"], [["n", "Ei"], ["m", "Brei"]]],
    ["-ie", "f", 2, ["Familie", "Energie", "Industrie"], [["n", "Knie"], ["n", "Genie"]]],
    ["-ik", "f", 2, ["Musik", "Politik", "Fabrik"], [["m", "Atlantik"]]],
    ["-ur", "f", 2, ["Natur", "Kultur", "Figur"], [["n", "Abitur"]]],
    ["-anz", "f", 2, ["Toleranz", "Distanz"], [["m", "Tanz"], ["m", "Kranz"]]],
    ["-in", "f", 2, ["Lehrerin", "Freundin", "Ärztin"], [["m", "Termin"], ["n", "Benzin"]]],
    ["-e", "f", 2, ["Lampe", "Straße", "Tasche"], [["m", "Name"], ["m", "Junge"], ["n", "Auge"], ["n", "Ende"]]],
    ["-chen", "n", 3, ["Mädchen", "Brötchen", "Häuschen"], []],
    ["-lein", "n", 3, ["Fräulein", "Büchlein"], []],
    ["-ment", "n", 2, ["Dokument", "Instrument", "Argument"], [["m", "Moment"], ["m", "Zement"]]],
    ["-um", "n", 2, ["Museum", "Zentrum", "Datum"], [["m", "Baum"], ["m", "Raum"], ["m", "Konsum"]]],
    ["-ma", "n", 2, ["Thema", "Klima", "Drama"], [["f", "Firma"], ["f", "Oma"]]],
    ["-nis", "n", 2, ["Ergebnis", "Zeugnis", "Erlebnis"], [["f", "Erlaubnis"], ["f", "Kenntnis"]]],
    ["-tum", "n", 2, ["Eigentum", "Christentum"], [["m", "Irrtum"], ["m", "Reichtum"]]],
    ["-o", "n", 2, ["Kino", "Auto", "Büro"], [["f", "Disko"], ["m", "Euro"]]],
    ["Ge-", "n", 2, ["Gemüse", "Gesicht", "Gebäude"], [["f", "Geschichte"], ["m", "Geschmack"], ["f", "Gefahr"]]],
    ["-ling", "m", 3, ["Frühling", "Schmetterling", "Lehrling"], []],
    ["-ismus", "m", 3, ["Tourismus", "Optimismus"], []],
    ["-ist", "m", 3, ["Polizist", "Journalist", "Tourist"], []],
    ["-ig", "m", 3, ["Honig", "König", "Essig"], []],
    ["-or", "m", 2, ["Motor", "Doktor", "Autor"], [["n", "Labor"], ["n", "Tor"]]],
    ["-er", "m", 1, ["Lehrer", "Computer", "Fahrer"], [["f", "Mutter"], ["f", "Butter"], ["n", "Fenster"], ["n", "Zimmer"]]],
    ["-en", "m", 1, ["Garten", "Kuchen", "Regen"], [["n", "Zeichen"], ["n", "Essen"]]]
  ];

  /* ---------- 1. Ending explorer ---------- */
  var eBox = document.getElementById("endChips"), eOut = document.getElementById("endOut");
  function showEnd(e) {
    eOut.textContent = "";
    eOut.appendChild(el("p", null,
      '<span class="de" style="font-size:1.15rem;font-weight:700;direction:ltr;unicode-bidi:isolate"><b class="' + GCLS[e[1]] + '">' + ART[e[1]] + "</b> … " + esc(e[0]) + "</span> &nbsp;" +
      dots(e[2]) + ' <span class="muted">' + esc(T.level[e[2]]) + "</span>"));
    var ex = el("div", "rows");
    e[3].forEach(function (w) { var r = el("div", "row"); r.appendChild(el("span", "muted", "✓")); r.appendChild(el("span", null, withMean(e[1], w))); ex.appendChild(r); });
    e[4].forEach(function (x) { var r = el("div", "row"); r.appendChild(el("span", null, "⚠️")); r.appendChild(el("span", null, withMean(x[0], x[1]))); ex.appendChild(r); });
    eOut.appendChild(ex);
    if (!e[4].length) eOut.appendChild(el("p", "muted", esc(T.ui.noExceptions)));
    [].forEach.call(eBox.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", b.dataset.e === e[0] ? "true" : "false"); });
  }
  if (eBox) {
    ["f", "n", "m"].forEach(function (g) {
      var wrap = el("div", null);
      wrap.appendChild(el("p", null, '<b class="' + GCLS[g] + ' de">' + ART[g] + "</b>"));
      var chips = el("div", "seg");
      chips.style.marginTop = "4px";
      ENDINGS.filter(function (e) { return e[1] === g; }).forEach(function (e) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = e[0];
        b.dataset.e = e[0];
        b.style.borderColor = "var(--" + { m: "der", f: "die", n: "das" }[g] + ")";
        b.setAttribute("aria-pressed", "false");
        b.addEventListener("click", function () { showEnd(e); });
        chips.appendChild(b);
      });
      wrap.appendChild(chips);
      eBox.appendChild(wrap);
    });
    showEnd(ENDINGS[0]);
  }

  /* ---------- 2. Gender detective ---------- */
  // Words that break a rule (or need no rule), matched as the whole word.
  var EXACT = {};
  ENDINGS.forEach(function (e) { e[4].forEach(function (x) { EXACT[x[1].toLowerCase()] = x[0]; }); });
  [["m", "Löffel"], ["f", "Gabel"], ["n", "Messer"], ["n", "Bier"], ["m", "Wein"], ["f", "Sonne"], ["m", "Iran"], ["f", "Schweiz"],
   ["m", "Käse"], ["n", "Interesse"], ["m", "Gedanke"], ["f", "Antwort"], ["n", "Essen"], ["n", "Leben"], ["n", "Wasser"],
   ["m", "Vater"], ["f", "Woche"], ["f", "Nacht"], ["n", "Jahr"], ["m", "Monat"], ["m", "Mond"], ["n", "Gewitter"], ["m", "Kuchen"], ["m", "Knochen"], ["n", "Geld"],
   ["m", "Schnee"], ["m", "Wind"], ["n", "Schwein"], ["f", "Maus"], ["m", "Bus"], ["n", "Herz"], ["n", "Ohr"], ["m", "Sprung"], ["m", "Schwung"], ["m", "Dung"]
  ].forEach(function (x) { EXACT[x[1].toLowerCase()] = x[0]; });
  // Common last parts of compounds: the last word decides the gender.
  var HEADS = { haus: "n", "tür": "f", zimmer: "n", schrank: "m", tisch: "m", stuhl: "m", buch: "n", tag: "m", zeit: "f",
    stadt: "f", platz: "m", weg: "m", mann: "m", frau: "f", kind: "n", wasser: "n", auto: "n", bahn: "f", land: "n",
    wort: "n", hand: "f", "fuß": "m", kopf: "m", bett: "n", brot: "n", geld: "n", jahr: "n", karte: "f", stelle: "f",
    schule: "f", arbeit: "f", fenster: "n", saft: "m", tee: "m", markt: "m", zug: "m", berg: "m", see: "m", "stück": "n", hof: "m", raum: "m", schuh: "m", licht: "n", spiel: "n", tier: "n" };
  function detect(raw) {
    var w = raw.trim().replace(/^(der|die|das)\s+/i, "");
    if (!w) return null;
    var lw = w.toLowerCase();
    var name = w.charAt(0).toUpperCase() + w.slice(1);
    if (EXACT[lw]) return { g: EXACT[lw], why: T.ui.byKnown, w: name };
    if (HEADS[lw]) return { g: HEADS[lw], why: T.ui.byKnown, w: name };
    var head = null;
    Object.keys(HEADS).forEach(function (h) {
      if (lw.length > h.length + 1 && lw.slice(-h.length) === h && (!head || h.length > head.length)) head = h;
    });
    var best = null;
    ENDINGS.forEach(function (e) {
      var hit, len;
      if (e[0] === "Ge-") { hit = lw.indexOf("ge") === 0 && lw.length > 4; len = 1.5; }
      else { var s = e[0].slice(1); hit = lw.length > s.length + 1 && lw.slice(-s.length) === s; len = s.length; }
      if (!hit) return;
      // Higher reliability wins; on a tie Ge- beats a weak ending, else the longer ending.
      if (!best || e[2] > best.e[2] || (e[2] === best.e[2] && (e[0] === "Ge-" ? best.e[2] < 3 : len > best.len))) best = { e: e, len: len };
    });
    if (best && best.e[2] === 3) return { g: best.e[1], why: T.ui.byEnding.replace("{e}", best.e[0]), lvl: 3, w: name };
    if (head) {
      var hn = head.charAt(0).toUpperCase() + head.slice(1);
      return { g: HEADS[head], why: T.ui.byHead.replace("{h}", ART[HEADS[head]] + " " + hn), lvl: 3, w: name };
    }
    if (best) return { g: best.e[1], why: T.ui.byEnding.replace("{e}", best.e[0]), lvl: best.e[2], w: name };
    var syll = (lw.match(/[aeiouäöüy]+/g) || []).length;
    if (syll === 1) return { g: "m", why: T.ui.byShort, lvl: 1, w: name };
    return { g: null, why: T.ui.noRule, w: name };
  }
  var dIn = document.getElementById("detIn"), dOut = document.getElementById("detOut");
  function drawDetect() {
    var r = detect(dIn.value);
    dOut.textContent = "";
    if (!r) { dOut.appendChild(el("p", "muted", esc(T.ui.detHint))); return; }
    if (r.g) {
      dOut.appendChild(el("p", null, '<span style="font-size:1.25rem">' + withMean(r.g, r.w) + "</span>"));
      dOut.appendChild(el("p", null, (r.lvl ? dots(r.lvl) + " " : "") + esc(r.why)));
    } else {
      dOut.appendChild(el("p", null, '<span class="de" style="font-size:1.25rem">??? ' + esc(r.w) + "</span>"));
      dOut.appendChild(el("p", null, esc(r.why)));
    }
  }
  if (dIn) {
    dIn.addEventListener("input", drawDetect);
    [].forEach.call(document.querySelectorAll("#detTry button"), function (b) {
      b.addEventListener("click", function () { dIn.value = b.textContent; drawDetect(); });
    });
    drawDetect();
  }

  /* ---------- 3. Guessing game ---------- */
  var GAME = [["Zeitung", "f"], ["Mädchen", "n"], ["Frühling", "m"], ["Freiheit", "f"], ["Museum", "n"], ["Lehrerin", "f"],
    ["Kino", "n"], ["Gemüse", "n"], ["Montag", "m"], ["Regen", "m"], ["Sonne", "f"], ["Bier", "n"], ["Wein", "m"],
    ["Name", "m"], ["Haustür", "f"], ["Kühlschrank", "m"], ["Lampe", "f"], ["Thema", "n"], ["Polizei", "f"], ["Honig", "m"],
    ["Ergebnis", "n"], ["Musik", "f"], ["Löffel", "m"], ["Gabel", "f"], ["Messer", "n"], ["Essen", "n"], ["Tourismus", "m"],
    ["Junge", "m"], ["Iran", "m"], ["Information", "f"]];
  var gBox = document.getElementById("game");
  if (gBox) {
    var order, gi, score, done;
    var say = el("p", "say"), opts = el("div", "opts"), fb = el("p", "fb"), meta = el("div", "meta");
    var cnt = el("span", "muted"), next = el("button", "next", "");
    next.type = "button";
    meta.appendChild(cnt); meta.appendChild(next);
    gBox.appendChild(say); gBox.appendChild(opts); gBox.appendChild(fb); gBox.appendChild(meta);
    function start() {
      order = GAME.slice();
      for (var i = order.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = order[i]; order[i] = order[j]; order[j] = t; }
      gi = 0; score = 0; draw();
    }
    function count() { cnt.textContent = T.ui.gameCount.replace("{i}", gi + 1).replace("{n}", order.length).replace("{s}", score); }
    function draw() {
      done = false;
      var w = order[gi];
      say.innerHTML = '<span class="muted">___</span> ' + esc(w[0]);
      opts.textContent = "";
      fb.textContent = "";
      next.style.visibility = "hidden";
      count();
      ["m", "f", "n"].forEach(function (g) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = ART[g];
        b.style.color = "var(--" + { m: "der", f: "die", n: "das" }[g] + ")";
        b.addEventListener("click", function () {
          if (done) return;
          done = true;
          var ok = g === w[1];
          if (ok) score++;
          b.classList.add(ok ? "right" : "wrong");
          say.innerHTML = withMean(w[1], w[0]);
          fb.innerHTML = (ok ? "✓ " : "✗ ") + T.why[w[0]];
          next.textContent = gi === order.length - 1 ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          count();
          if (gi === order.length - 1) fb.innerHTML += "<br><strong>" + esc(T.ui.final.replace("{s}", score).replace("{n}", order.length)) + "</strong>";
        });
        opts.appendChild(b);
      });
    }
    next.addEventListener("click", function () { if (gi === order.length - 1) start(); else { gi++; draw(); } });
    start();
  }
})();
