/* Interactive parts of the Perfekt topic, shared by the fa and en pages.
 * German data lives here once; each page sets window.TOPIC with:
 *   mean {infinitive: meaning}, kinds {w,s,m}, kindWhy {w,s,m},
 *   prefixWhy {sep, insep, ier}, auxWhy {h, move, change, exc, hs},
 *   groups {…}, tenses {praes, praet, perf, plusq, fut}, drillTr [], drillWhy [],
 *   quizWhy [], ui {…}
 */
(function () {
  var T = window.TOPIC;
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }

  /* Participle segments, separated by ".":
   *   ge.mach.t          ge + stem + ending
   *   auf.ge.stand.en    separable prefix + ge + stem + ending
   *   be.zahl.t          inseparable prefix + stem + ending (no ge-)
   *   studier.t          -ieren verb: stem + ending (no ge-)
   * [infinitive, aux (h | s | hs), segments, kind (w weak, s strong, m mixed),
   *  present (ich), Präteritum (ich), sein group (move | change | exc), subject]
   */
  var VERBS = [
    ["machen", "h", "ge.mach.t", "w", "mache", "machte"],
    ["kaufen", "h", "ge.kauf.t", "w", "kaufe", "kaufte"],
    ["spielen", "h", "ge.spiel.t", "w", "spiele", "spielte"],
    ["lernen", "h", "ge.lern.t", "w", "lerne", "lernte"],
    ["arbeiten", "h", "ge.arbeit.et", "w", "arbeite", "arbeitete"],
    ["warten", "h", "ge.wart.et", "w", "warte", "wartete"],
    ["haben", "h", "ge.hab.t", "w", "habe", "hatte"],
    ["reisen", "s", "ge.reis.t", "w", "reise", "reiste", "move"],
    ["wandern", "s", "ge.wander.t", "w", "wandere", "wanderte", "move"],
    ["gehen", "s", "ge.gang.en", "s", "gehe", "ging", "move"],
    ["kommen", "s", "ge.komm.en", "s", "komme", "kam", "move"],
    ["fahren", "hs", "ge.fahr.en", "s", "fahre", "fuhr", "move"],
    ["fliegen", "hs", "ge.flog.en", "s", "fliege", "flog", "move"],
    ["schwimmen", "s", "ge.schwomm.en", "s", "schwimme", "schwamm", "move"],
    ["laufen", "s", "ge.lauf.en", "s", "laufe", "lief", "move"],
    ["fallen", "s", "ge.fall.en", "s", "falle", "fiel", "move"],
    ["essen", "h", "ge.gess.en", "s", "esse", "aß"],
    ["trinken", "h", "ge.trunk.en", "s", "trinke", "trank"],
    ["schreiben", "h", "ge.schrieb.en", "s", "schreibe", "schrieb"],
    ["lesen", "h", "ge.les.en", "s", "lese", "las"],
    ["sehen", "h", "ge.seh.en", "s", "sehe", "sah"],
    ["schlafen", "h", "ge.schlaf.en", "s", "schlafe", "schlief"],
    ["sprechen", "h", "ge.sproch.en", "s", "spreche", "sprach"],
    ["helfen", "h", "ge.holf.en", "s", "helfe", "half"],
    ["finden", "h", "ge.fund.en", "s", "finde", "fand"],
    ["nehmen", "h", "ge.nomm.en", "s", "nehme", "nahm"],
    ["geben", "h", "ge.geb.en", "s", "gebe", "gab"],
    ["sein", "s", "ge.wes.en", "s", "bin", "war", "exc"],
    ["bleiben", "s", "ge.blieb.en", "s", "bleibe", "blieb", "exc"],
    ["werden", "s", "ge.word.en", "s", "werde", "wurde", "change"],
    ["wachsen", "s", "ge.wachs.en", "s", "wachse", "wuchs", "change"],
    ["sterben", "s", "ge.storb.en", "s", "sterbe", "starb", "change"],
    ["bringen", "h", "ge.brach.t", "m", "bringe", "brachte"],
    ["denken", "h", "ge.dach.t", "m", "denke", "dachte"],
    ["kennen", "h", "ge.kann.t", "m", "kenne", "kannte"],
    ["wissen", "h", "ge.wuss.t", "m", "weiß", "wusste"],
    ["rennen", "s", "ge.rann.t", "m", "renne", "rannte", "move"],
    ["studieren", "h", "studier.t", "w", "studiere", "studierte"],
    ["telefonieren", "h", "telefonier.t", "w", "telefoniere", "telefonierte"],
    ["passieren", "s", "passier.t", "w", "passiert", "passierte", "change", "es"],
    ["bezahlen", "h", "be.zahl.t", "w", "bezahle", "bezahlte"],
    ["besuchen", "h", "be.such.t", "w", "besuche", "besuchte"],
    ["erklären", "h", "er.klär.t", "w", "erkläre", "erklärte"],
    ["verstehen", "h", "ver.stand.en", "s", "verstehe", "verstand"],
    ["vergessen", "h", "ver.gess.en", "s", "vergesse", "vergaß"],
    ["bekommen", "h", "be.komm.en", "s", "bekomme", "bekam"],
    ["verschwinden", "s", "ver.schwund.en", "s", "verschwinde", "verschwand", "change"],
    ["aufstehen", "s", "auf.ge.stand.en", "s", "stehe auf", "stand auf", "move"],
    ["ankommen", "s", "an.ge.komm.en", "s", "komme an", "kam an", "move"],
    ["einsteigen", "s", "ein.ge.stieg.en", "s", "steige ein", "stieg ein", "move"],
    ["umziehen", "s", "um.ge.zog.en", "s", "ziehe um", "zog um", "move"],
    ["einschlafen", "s", "ein.ge.schlaf.en", "s", "schlafe ein", "schlief ein", "change"],
    ["aufwachen", "s", "auf.ge.wach.t", "w", "wache auf", "wachte auf", "change"],
    ["einkaufen", "h", "ein.ge.kauf.t", "w", "kaufe ein", "kaufte ein"],
    ["anrufen", "h", "an.ge.ruf.en", "s", "rufe an", "rief an"],
    ["fernsehen", "h", "fern.ge.seh.en", "s", "sehe fern", "sah fern"],
    ["mitbringen", "h", "mit.ge.brach.t", "m", "bringe mit", "brachte mit"]
  ];
  var AUX = {
    ich: { h: ["habe", "hatte"], s: ["bin", "war"], fut: "werde" },
    es: { h: ["hat", "hatte"], s: ["ist", "war"], fut: "wird" }
  };

  function roles(segs) {
    if (segs.length === 4) return ["P", "G", "S", "E"];
    if (segs[0] === "ge") return ["G", "S", "E"];
    if (segs.length === 3) return ["I", "S", "E"];
    return ["S", "E"];
  }
  function participle(v) { return v[2].split(".").join(""); }
  function coloured(v) {
    var segs = v[2].split("."), r = roles(segs);
    return segs.map(function (s, i) { return '<span class="pp' + r[i] + '">' + esc(s) + "</span>"; }).join("");
  }
  function family(v) {
    var segs = v[2].split("."), r = roles(segs);
    if (r[0] === "P") return "sep";
    if (r[0] === "I") return "insep";
    if (r.length === 2) return "ier";
    return v[3];
  }

  /* ---------- 1. Verb lab ---------- */
  var labFam = document.getElementById("labFam"), labVerbs = document.getElementById("labVerbs"), labOut = document.getElementById("labOut");
  var FAMS = ["w", "s", "m", "ier", "insep", "sep"];
  var curFam = "w";
  function showVerb(v) {
    var subj = v[7] || "ich", ax = AUX[subj], aux = v[1] === "h" ? "h" : "s";
    var part = participle(v), inf = v[0];
    labOut.textContent = "";
    labOut.appendChild(el("p", null, '<span class="de" style="font-size:1.15rem;font-weight:700">' + esc(inf) + '</span> <span class="mean">' + esc(T.mean[inf] || "") + "</span>"));
    var big = el("p", "ppbig de", coloured(v));
    labOut.appendChild(big);
    var why = el("ul", "ppwhy");
    var fam = family(v);
    if (fam === "sep" || fam === "insep" || fam === "ier") why.appendChild(el("li", null, T.prefixWhy[fam]));
    why.appendChild(el("li", null, T.kindWhy[v[3]]));
    var auxKey = v[1] === "hs" ? "hs" : v[1] === "h" ? "h" : v[6];
    why.appendChild(el("li", null, T.auxWhy[auxKey]));
    labOut.appendChild(why);
    var rows = el("div", "rows");
    var lines = [
      ["praes", subj + " " + v[4]],
      ["perf", subj + " <b>" + ax[aux][0] + "</b> … " + part],
      ["praet", subj + " " + v[5]],
      ["plusq", subj + " <b>" + ax[aux][1] + "</b> … " + part],
      ["fut", subj + " <b>" + ax.fut + "</b> … " + inf]
    ];
    lines.forEach(function (l) {
      var r = el("div", "row");
      r.appendChild(el("span", "tname", esc(T.tenses[l[0]])));
      r.appendChild(el("span", "de", l[1]));
      rows.appendChild(r);
    });
    labOut.appendChild(rows);
    [].forEach.call(labVerbs.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", b.dataset.v === inf ? "true" : "false"); });
  }
  function drawFam() {
    labVerbs.textContent = "";
    var first = null;
    VERBS.filter(function (v) { return family(v) === curFam; }).forEach(function (v) {
      var b = el("button", null, null);
      b.type = "button"; b.textContent = v[0]; b.dataset.v = v[0];
      b.addEventListener("click", function () { showVerb(v); });
      labVerbs.appendChild(b);
      if (!first) first = v;
    });
    [].forEach.call(labFam.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", b.dataset.f === curFam ? "true" : "false"); });
    showVerb(first);
  }
  if (labFam) {
    FAMS.forEach(function (f) {
      var b = el("button", null, null);
      b.type = "button"; b.textContent = T.fams[f]; b.dataset.f = f;
      b.addEventListener("click", function () { curFam = f; drawFam(); });
      labFam.appendChild(b);
    });
    drawFam();
  }

  /* ---------- 2. sein verbs list ---------- */
  // [infinitive, participle, group]; fahren/fliegen take haben with an object.
  var SEIN = [
    ["gehen", "gegangen", "move"], ["kommen", "gekommen", "move"], ["fahren", "gefahren", "move"], ["fliegen", "geflogen", "move"],
    ["laufen", "gelaufen", "move"], ["rennen", "gerannt", "move"], ["schwimmen", "geschwommen", "move"], ["wandern", "gewandert", "move"],
    ["reisen", "gereist", "move"], ["fallen", "gefallen", "move"], ["springen", "gesprungen", "move"], ["steigen", "gestiegen", "move"],
    ["klettern", "geklettert", "move"], ["fliehen", "geflohen", "move"], ["folgen", "gefolgt", "move"],
    ["abfahren", "abgefahren", "move"], ["losfahren", "losgefahren", "move"], ["ankommen", "angekommen", "move"],
    ["mitkommen", "mitgekommen", "move"], ["zurückkommen", "zurückgekommen", "move"], ["aufstehen", "aufgestanden", "move"],
    ["einsteigen", "eingestiegen", "move"], ["aussteigen", "ausgestiegen", "move"], ["umsteigen", "umgestiegen", "move"],
    ["einziehen", "eingezogen", "move"], ["ausziehen", "ausgezogen", "move"], ["umziehen", "umgezogen", "move"],
    ["werden", "geworden", "change"], ["einschlafen", "eingeschlafen", "change"], ["aufwachen", "aufgewacht", "change"],
    ["wachsen", "gewachsen", "change"], ["sterben", "gestorben", "change"], ["passieren", "passiert", "change"],
    ["geschehen", "geschehen", "change"], ["explodieren", "explodiert", "change"], ["verschwinden", "verschwunden", "change"],
    ["entstehen", "entstanden", "change"], ["schmelzen", "geschmolzen", "change"], ["gelingen", "gelungen", "change"],
    ["erschrecken", "erschrocken", "change"],
    ["sein", "gewesen", "exc"], ["bleiben", "geblieben", "exc"], ["begegnen", "begegnet", "exc"]
  ];
  var sList = document.getElementById("slist"), sSearch = document.getElementById("ssearch"), sFilter = document.getElementById("sfilter"), sCount = document.getElementById("scount");
  var sGroup = "all";
  function drawSein() {
    var q = (sSearch.value || "").trim().toLowerCase();
    sList.textContent = "";
    var n = 0;
    SEIN.forEach(function (v) {
      if (sGroup !== "all" && v[2] !== sGroup) return;
      var m = T.mean[v[0]] || "";
      if (q && v[0].toLowerCase().indexOf(q) < 0 && v[1].toLowerCase().indexOf(q) < 0 && m.toLowerCase().indexOf(q) < 0) return;
      n++;
      var r = el("div", "row");
      r.appendChild(el("span", "de", "<b>" + esc(v[0]) + "</b> → <b class=\"aux\">ist</b> " + esc(v[1])));
      r.appendChild(el("span", "tr muted", esc(m) + (v[0] === "fahren" || v[0] === "fliegen" ? " · " + esc(T.ui.withObj) : "")));
      sList.appendChild(r);
    });
    sCount.textContent = T.ui.count.replace("{n}", n);
  }
  if (sList) {
    ["all", "move", "change", "exc"].forEach(function (g) {
      var b = el("button", null, null);
      b.type = "button"; b.textContent = T.groups[g]; b.dataset.g = g;
      b.setAttribute("aria-pressed", g === sGroup ? "true" : "false");
      b.addEventListener("click", function () {
        sGroup = g;
        [].forEach.call(sFilter.querySelectorAll("button"), function (x) { x.setAttribute("aria-pressed", x.dataset.g === g ? "true" : "false"); });
        drawSein();
      });
      sFilter.appendChild(b);
    });
    sSearch.addEventListener("input", drawSein);
    drawSein();
  }

  /* ---------- 3. haben or sein drill ---------- */
  var DRILL = [
    ["Ich ___ nach Hause gegangen.", ["habe", "bin"], 1],
    ["Wir ___ Pizza gegessen.", ["haben", "sind"], 0],
    ["Er ___ um sieben aufgestanden.", ["hat", "ist"], 1],
    ["Sie ___ den ganzen Tag gearbeitet.", ["hat", "ist"], 0],
    ["Ich ___ gestern zu Hause geblieben.", ["habe", "bin"], 1],
    ["Er ___ ganz rot geworden.", ["hat", "ist"], 1],
    ["Ich ___ das Auto in die Garage gefahren.", ["habe", "bin"], 0],
    ["Wir ___ nach Spanien gefahren.", ["haben", "sind"], 1],
    ["Er ___ den ganzen Abend getanzt.", ["hat", "ist"], 0],
    ["Ich ___ sofort eingeschlafen.", ["habe", "bin"], 1],
    ["Was ___ passiert?", ["hat", "ist"], 1],
    ["Ich ___ mich aufs Sofa gesetzt.", ["habe", "bin"], 0]
  ];
  var dBox = document.getElementById("drill");
  if (dBox) {
    var di = 0, score = 0, done = false;
    var say = el("p", "say"), opts = el("div", "opts"), fb = el("p", "fb"), meta = el("div", "meta");
    var cnt = el("span", "muted"), next = el("button", "next", "");
    next.type = "button";
    meta.appendChild(cnt); meta.appendChild(next);
    dBox.appendChild(say); dBox.appendChild(opts); dBox.appendChild(fb); dBox.appendChild(meta);
    function count() { cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", DRILL.length).replace("{s}", score); }
    function draw() {
      done = false;
      var d = DRILL[di];
      say.textContent = d[0];
      opts.textContent = ""; fb.textContent = "";
      next.style.visibility = "hidden";
      count();
      d[1].forEach(function (o, k) {
        var b = el("button", null, null);
        b.type = "button"; b.textContent = o;
        b.addEventListener("click", function () {
          if (done) return;
          done = true;
          var ok = k === d[2];
          if (ok) score++;
          b.classList.add(ok ? "right" : "wrong");
          say.innerHTML = esc(d[0]).replace("___", '<b class="aux">' + esc(d[1][d[2]]) + "</b>");
          fb.innerHTML = (ok ? "✓ " : "✗ ") + T.drillWhy[di] + '<br><span class="muted">' + esc(T.drillTr[di]) + "</span>";
          var last = di === DRILL.length - 1;
          next.textContent = last ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          count();
          if (last) fb.innerHTML += "<br><strong>" + esc(T.ui.final.replace("{s}", score).replace("{n}", DRILL.length)) + "</strong>";
        });
        opts.appendChild(b);
      });
    }
    next.addEventListener("click", function () { if (di === DRILL.length - 1) { di = 0; score = 0; } else di++; draw(); });
    draw();
  }

  /* ---------- 4. Self-check: which participle? ---------- */
  var QUIZ = [
    ["machen", ["gemacht", "gemachen"], 0],
    ["gehen", ["gegeht", "gegangen"], 1],
    ["studieren", ["gestudiert", "studiert"], 1],
    ["bezahlen", ["bezahlt", "gebezahlt"], 0],
    ["aufstehen", ["geaufstanden", "aufgestanden"], 1],
    ["bringen", ["gebringt", "gebracht"], 1],
    ["trinken", ["getrunken", "getrinkt"], 0],
    ["verstehen", ["verstanden", "geverstanden"], 0],
    ["anrufen", ["geanruft", "angerufen"], 1],
    ["arbeiten", ["gearbeitet", "gearbeitt"], 0]
  ];
  var qBox = document.getElementById("quiz");
  if (qBox) {
    QUIZ.forEach(function (q, i) {
      var card = el("div", "q");
      card.appendChild(el("p", null, '<span class="de">' + esc(q[0]) + ' → ?</span> <span class="mean">' + esc(T.mean[q[0]] || "") + "</span>"));
      var o = el("div", "opts"), f = el("p", "fb muted", esc(T.ui.pick));
      q[1].forEach(function (opt, k) {
        var b = el("button", null, null);
        b.type = "button"; b.textContent = opt;
        b.addEventListener("click", function () {
          if (k === q[2]) {
            b.classList.add("right");
            f.className = "fb";
            f.innerHTML = "✓ " + T.quizWhy[i];
          } else {
            b.classList.add("wrong");
            f.className = "fb";
            f.textContent = T.ui.tryAgain;
          }
        });
        o.appendChild(b);
      });
      card.appendChild(o); card.appendChild(f);
      qBox.appendChild(card);
    });
  }
})();
