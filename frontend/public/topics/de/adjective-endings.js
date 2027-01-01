/* Interactive parts of the "adjective-endings" topic, shared by the fa and en
 * pages, and by the printable sheet (frontend/scripts/sheets/). German data
 * lives here once; each page sets window.TOPIC before loading this script:
 *   np {def|dies|ein|unser|none: {m,n,f,p}}, frameTr {N,A,D,G, Np}
 *   step {art, naked, none, restE, restEn, restPl, flag, gen, einPl}
 *   types {all,der,ein,zero}, wmean {id}, wtr {id}, wwhy {id}
 *   drillTr [], drillWhy [], quizTr [], quizWhy [], ui {…small labels}
 *
 * Markup in German strings: [er|m] = the signal ("flag") in the gender colour
 * (m/f/n/p), {en} = an ending at rest.
 */
(function () {
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }
  function mark(s) {
    return esc(s).replace(/\[([^|\]]+)\|([mfnp])\]/g, '<span class="sig $2">$1</span>').replace(/\{([^}]+)\}/g, '<span class="rest">$1</span>');
  }

  /* ---------- The model, as code ---------- */
  var CASES = ["N", "A", "D", "G"];
  // The flag of each gender and case: the ending der/die/das would show.
  var FLAG = {
    m: { N: "er", A: "en", D: "em", G: "es" },
    n: { N: "es", A: "es", D: "em", G: "es" },
    f: { N: "e", A: "e", D: "er", G: "er" },
    p: { N: "e", A: "e", D: "en", G: "er" }
  };
  var DEF = {
    m: { N: "d[er|m]", A: "d[en|m]", D: "d[em|m]", G: "d[es|m]" },
    n: { N: "d[as|n]", A: "d[as|n]", D: "d[em|n]", G: "d[es|n]" },
    f: { N: "d[ie|f]", A: "d[ie|f]", D: "d[er|f]", G: "d[er|f]" },
    p: { N: "d[ie|p]", A: "d[ie|p]", D: "d[en|p]", G: "d[er|p]" }
  };
  var NOUN = {
    m: { N: "Kaffee", A: "Kaffee", D: "Kaffee", G: "Kaffees" },
    n: { N: "Brot", A: "Brot", D: "Brot", G: "Brotes" },
    f: { N: "Suppe", A: "Suppe", D: "Suppe", G: "Suppe" },
    p: { N: "Freunde", A: "Freunde", D: "Freunden", G: "Freunde" }
  };
  var STEM = { dies: "dies", ein: "ein", unser: "unser", kein: "kein", mein: "mein" };
  /** kind: who carries the flag. art = the word in front; adj = the adjective;
   * noun = the genitive -s. rest: the adjective's ending when it rests. */
  function phrase(type, g, c) {
    if (type === "ein" && g === "p") type = "none";
    var flag = FLAG[g][c], noun = NOUN[g][c], front = "", kind = "art", end;
    if (type === "none") {
      kind = c === "G" && (g === "m" || g === "n") ? "noun" : "adj";
    } else if (type === "def") {
      front = DEF[g][c];
    } else {
      var bare = type !== "dies" && ((g === "m" && c === "N") || (g === "n" && (c === "N" || c === "A")));
      front = STEM[type] + (bare ? "" : "[" + flag + "|" + g + "]");
      if (bare) kind = "adj";
    }
    if (kind === "adj") end = flag;
    else if (kind === "noun") { end = "en"; noun = noun.replace(/s$/, "[s|" + g + "]"); }
    else end = g !== "p" && (c === "N" || (c === "A" && g !== "m")) ? "e" : "en";
    return {
      kind: kind, end: end, flag: flag, front: front, type: type,
      text: (front ? front + " " : "") + "gut" + (kind === "adj" ? "[" + end + "|" + g + "]" : "{" + end + "}") + " " + noun
    };
  }
  function mapTable(type, cols, head) {
    var h = '<table class="amap"><thead><tr><th></th>' + cols.map(function (g) {
      return '<th class="g' + { m: "M", n: "N", f: "F", p: "P" }[g] + '">' + esc(head[g]) + "</th>";
    }).join("") + "</tr></thead><tbody>";
    CASES.forEach(function (c) {
      h += '<tr><th><span class="badge ' + c + '">' + { N: "Nom", A: "Akk", D: "Dat", G: "Gen" }[c] + "</span></th>" + cols.map(function (g) {
        var p = phrase(type, g, c);
        return '<td class="' + (p.kind === "adj" ? "z-sig" : p.end === "e" ? "z-e" : "z-en") + '">' + mark(p.text) + "</td>";
      }).join("") + "</tr>";
    });
    return h + "</tbody></table>";
  }
  window.ADJ = { phrase: phrase, mark: mark, mapTable: mapTable };

  var T = window.TOPIC;
  if (!T) return; // the printable sheet only needs the model

  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function fill(s, o) { return s.replace(/\{(\w+)\}/g, function (_m, k) { return o[k]; }); }
  function de(s) { return '<span class="de">' + s + "</span>"; }
  function seg(box, items, onPick) {
    items.forEach(function (it, i) {
      var b = el("button");
      b.type = "button";
      b.textContent = it[1];
      b.setAttribute("aria-pressed", i === 0 ? "true" : "false");
      b.addEventListener("click", function () {
        [].forEach.call(box.children, function (x) { x.setAttribute("aria-pressed", "false"); });
        b.setAttribute("aria-pressed", "true");
        onPick(it[0]);
      });
      box.appendChild(b);
    });
  }

  /* ---------- 1. The three maps ---------- */
  [].forEach.call(document.querySelectorAll("[data-map]"), function (box) {
    var t = box.getAttribute("data-map"), cols = ["m", "n", "f", "p"];
    box.innerHTML = mapTable(t, t === "ein" ? cols.slice(0, 3) : cols, T.ui.cols);
    if (t === "ein") {
      // ein has no plural: show the family's plural with mein.
      [].forEach.call(box.querySelectorAll("tr"), function (tr, i) {
        tr.insertAdjacentHTML("beforeend", i === 0 ? '<th class="gP">' + esc(T.ui.cols.p) + "</th>"
          : '<td class="z-en">' + mark(phrase("mein", "p", CASES[i - 1]).text) + "</td>");
      });
    }
  });

  /* ---------- 2. Ending lab ---------- */
  var out = document.getElementById("labOut");
  if (out) {
    var st = { t: "def", g: "m", c: "N" };
    var FRAME = { N: ["Hier ist ", "."], A: ["für ", ""], D: ["mit ", ""], G: ["wegen ", ""] };
    var drawLab = function () {
      var p = phrase(st.t, st.g, st.c), f = FRAME[st.c], np = T.np[st.t][st.g];
      var pre = st.c === "N" && st.g === "p" ? "Hier sind " : f[0];
      var front = p.front.replace(/\[([^|]+)\|.\]/, "$1"), why = [];
      if (st.t === "ein" && st.g === "p") why.push(T.step.einPl);
      if (p.kind === "art") {
        why.push(fill(T.step.art, { w: de(mark(p.front)) }));
        why.push(fill(p.end === "e" ? T.step.restE : st.g === "p" ? T.step.restPl : T.step.restEn, { w: de(esc(front)) }));
      } else if (p.kind === "noun") why.push(T.step.gen);
      else {
        why.push(p.front ? fill(T.step.naked, { w: de(esc(front)) }) : T.step.none);
        why.push(fill(T.step.flag, { e: de(mark("[" + p.end + "|" + st.g + "]")) }));
      }
      out.innerHTML = '<p class="say">' + esc(pre) + mark(p.text) + f[1] + "</p>" +
        '<p class="muted tr" style="text-align:center">' + esc(fill(T.frameTr[st.c === "N" && st.g === "p" ? "Np" : st.c], { x: np })) + "</p>" +
        '<ol class="ppwhy">' + why.map(function (w) { return "<li>" + w + "</li>"; }).join("") + "</ol>";
    };
    seg(document.getElementById("labType"), [["def", "der / die / das"], ["dies", "dieser"], ["ein", "ein"], ["unser", "unser"], ["none", "–"]], function (v) { st.t = v; drawLab(); });
    seg(document.getElementById("labNoun"), [["m", "der Kaffee"], ["n", "das Brot"], ["f", "die Suppe"], ["p", "die Freunde"]], function (v) { st.g = v; drawLab(); });
    seg(document.getElementById("labCase"), [["N", "Nominativ"], ["A", "Akkusativ"], ["D", "Dativ"], ["G", "Genitiv"]], function (v) { st.c = v; drawLab(); });
    drawLab();
  }

  /* ---------- 3. The word in front: explorer ---------- */
  // [id, headword, family, example]
  var WORDS = [
    ["der", "der, die, das", "der", "D[as|n] klein{e} Café ist neu."],
    ["dieser", "dieser", "der", "Dies[er|m] alt{e} Baum ist krank."],
    ["jeder", "jeder", "der", "Ich schreibe jed[es|n] neu{e} Wort auf."],
    ["jener", "jener", "der", "An jen[em|m] kalt{en} Abend blieb er zu Hause."],
    ["welcher", "welcher?", "der", "Welch[e|f] rot{e} Jacke gehört dir?"],
    ["mancher", "mancher", "der", "Manch[er|m] gut{e} Plan scheitert."],
    ["solche", "solche", "der", "Solch[e|p] klein{en} Fehler macht jeder."],
    ["alle", "alle", "der", "All[e|p] neu{en} Schüler bekommen ein Buch."],
    ["alles", "alles", "der", "Ich wünsche dir all[es|n] Gut{e}."],
    ["beide", "beide", "der", "Beid[e|p] klein{en} Kinder schlafen."],
    ["im", "im, am, zum, vom", "der", "Wir treffen uns i[m|n] klein{en} Café."],
    ["zur", "zur", "der", "Ich gehe zu[r|f] neu{en} Ärztin."],
    ["ein", "ein", "ein", "Wir suchen ein ruhig[es|n] Zimmer."],
    ["eine", "eine", "ein", "Ich habe ein[e|f] kurz{e} Frage."],
    ["kein", "kein", "ein", "Das ist kein gut[er|m] Plan."],
    ["keine-pl", "keine (Plural)", "ein", "Wir haben kein[e|p] frei{en} Plätze mehr."],
    ["mein", "mein", "ein", "Mein klein[er|m] Bruder lernt Deutsch."],
    ["meine-pl", "meine (Plural)", "ein", "Mein[e|p] alt{en} Freunde wohnen in Berlin."],
    ["dein", "dein", "ein", "Ist das dein neu[es|n] Fahrrad?"],
    ["sein", "sein", "ein", "Sein alt[er|m] Computer ist kaputt."],
    ["ihr", "ihr / Ihr", "ein", "Ihr neu[es|n] Kleid ist blau."],
    ["unser", "unser", "ein", "Unser neu[er|m] Nachbar ist nett."],
    ["euer", "euer", "ein", "Euer groß[er|m] Hund ist lieb."],
    ["irgendein", "irgendein", "ein", "Hast du irgendein gut[es|n] Buch?"],
    ["so-ein", "so ein", "ein", "So ein schön[er|m] Tag!"],
    ["none", "–", "zero", "Ich trinke gern schwarz[en|m] Kaffee."],
    ["zwei", "zwei, drei, zehn …", "zero", "Sie hat zwei klein[e|p] Kinder."],
    ["viele", "viele", "zero", "Viel[e|p] jung[e|p] Leute ziehen nach Berlin."],
    ["wenige", "wenige", "zero", "Nur wenig[e|p] alt[e|p] Häuser stehen noch."],
    ["einige", "einige", "zero", "Ich habe einig[e|p] gut[e|p] Ideen."],
    ["mehrere", "mehrere", "zero", "Es gibt mehrer[e|p] gut[e|p] Gründe."],
    ["ein-paar", "ein paar", "zero", "Wir haben ein paar nett[e|p] Nachbarn."],
    ["viel", "viel, wenig", "zero", "Ich trinke viel kalt[es|n] Wasser."],
    ["mehr", "mehr", "zero", "Wir brauchen mehr frisch[e|f] Luft."],
    ["etwas", "etwas, nichts", "zero", "Gibt es etwas Neu[es|n]?"],
    ["annas", "Annas, Toms …", "zero", "Annas neu[er|m] Job ist anstrengend."],
    ["dessen", "dessen, deren", "zero", "Das ist Tom, dessen neu[es|n] Auto rot ist."]
  ];
  var vList = document.getElementById("vlist");
  if (vList) {
    var vSearch = document.getElementById("vsearch"), fam = "all";
    var drawWords = function () {
      var q = vSearch.value.trim().toLowerCase(), n = 0;
      vList.textContent = "";
      WORDS.forEach(function (w) {
        if (fam !== "all" && w[2] !== fam) return;
        if (q && (w[1] + " " + T.wmean[w[0]]).toLowerCase().indexOf(q) < 0) return;
        n++;
        var d = el("details");
        d.appendChild(el("summary", null, de(esc(w[1])) + '<span class="muted">' + esc(T.wmean[w[0]]) + "</span>"));
        d.appendChild(el("p", "ex", mark(w[3])));
        d.appendChild(el("p", "muted tr", esc(T.wtr[w[0]])));
        d.appendChild(el("p", "why", T.wwhy[w[0]]));
        vList.appendChild(d);
      });
      document.getElementById("vcount").textContent = T.ui.count.replace("{n}", n);
    };
    seg(document.getElementById("vfilter"), ["all", "der", "ein", "zero"].map(function (k) { return [k, T.types[k]]; }), function (v) { fam = v; drawWords(); });
    vSearch.addEventListener("input", drawWords);
    drawWords();
  }

  /* ---------- 4. Drill ---------- */
  // [with a gap, answer, full marked sentence]
  var DRILL = [
    ["Das ist ein gut___ Film.", "er", "Das ist ein gut[er|m] Film."],
    ["Der neu___ Nachbar ist nett.", "e", "D[er|m] neu{e} Nachbar ist nett."],
    ["Ich kaufe ein neu___ Handy.", "es", "Ich kaufe ein neu[es|n] Handy."],
    ["Ich trinke gern kalt___ Wasser.", "es", "Ich trinke gern kalt[es|n] Wasser."],
    ["Ich suche einen gut___ Arzt.", "en", "Ich suche ein[en|m] gut{en} Arzt."],
    ["Wir wohnen in einer klein___ Stadt.", "en", "Wir wohnen in ein[er|f] klein{en} Stadt."],
    ["Mit frisch___ Brot schmeckt es besser.", "em", "Mit frisch[em|n] Brot schmeckt es besser."],
    ["Die alt___ Häuser sind schön.", "en", "D[ie|p] alt{en} Häuser sind schön."],
    ["Hier stehen viele alt___ Häuser.", "e", "Hier stehen viel[e|p] alt[e|p] Häuser."],
    ["Unser neu___ Lehrer kommt aus Wien.", "er", "Unser neu[er|m] Lehrer kommt aus Wien."],
    ["Das ist meine klein___ Schwester.", "e", "Das ist mein[e|f] klein{e} Schwester."],
    ["Trotz schlecht___ Wetters gehen wir raus.", "en", "Trotz schlecht{en} Wetter[s|n] gehen wir raus."],
    ["Welches rot___ Kleid meinst du?", "e", "Welch[es|n] rot{e} Kleid meinst du?"],
    ["Ich habe heute keine gut___ Ideen.", "en", "Ich habe heute kein[e|p] gut{en} Ideen."]
  ];
  var dBox = document.getElementById("drill");
  if (dBox) {
    var order, di, score, answered;
    var say = el("p", "say"), opts = el("div", "opts"), fb = el("div", "fb"), meta = el("div", "meta"), cnt = el("span", "muted"), next = el("button", "next");
    next.type = "button";
    meta.appendChild(cnt); meta.appendChild(next);
    [say, opts, fb, meta].forEach(function (x) { dBox.appendChild(x); });
    var count = function () { cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", DRILL.length).replace("{s}", score); };
    var start = function () {
      order = DRILL.map(function (_d, i) { return i; });
      for (var i = order.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), x = order[i]; order[i] = order[j]; order[j] = x; }
      di = 0; score = 0;
    };
    var drawDrill = function () {
      var k = order[di], d = DRILL[k];
      answered = false;
      say.innerHTML = esc(d[0]).replace("___", '<span class="muted">__</span>');
      opts.textContent = ""; fb.textContent = "";
      next.style.visibility = "hidden";
      count();
      ["e", "en", "er", "es", "em"].forEach(function (w) {
        var b = el("button", null, "-" + w);
        b.type = "button";
        b.dataset.w = w;
        b.addEventListener("click", function () {
          if (answered) return;
          answered = true;
          var ok = w === d[1];
          if (ok) score++; else b.classList.add("wrong");
          opts.querySelector('[data-w="' + d[1] + '"]').classList.add("right");
          say.innerHTML = mark(d[2]);
          fb.innerHTML = '<p class="muted tr" style="text-align:center">' + esc(T.drillTr[k]) + "</p><p>" + (ok ? "✓ " : "✗ ") + T.drillWhy[k] + "</p>";
          next.textContent = di === DRILL.length - 1 ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          count();
        });
        opts.appendChild(b);
      });
    };
    next.addEventListener("click", function () { if (di === DRILL.length - 1) start(); else di++; drawDrill(); });
    start(); drawDrill();
  }

  /* ---------- 5. Self-check ---------- */
  // [with a gap, options, answer, full marked sentence]
  var QUIZ = [
    ["Das ist der ___ Zug.", ["schnelle", "schneller"], "schnelle", "Das ist d[er|m] schnell{e} Zug."],
    ["Heute ist ein ___ Tag.", ["schöne", "schöner"], "schöner", "Heute ist ein schön[er|m] Tag."],
    ["Mein ___ Auto ist blau.", ["neue", "neues"], "neues", "Mein neu[es|n] Auto ist blau."],
    ["Ich fahre mit dem ___ Bus.", ["letzten", "letztem"], "letzten", "Ich fahre mit d[em|m] letzt{en} Bus."],
    ["Ich mag ___ Tee.", ["starker", "starken"], "starken", "Ich mag stark[en|m] Tee."],
    ["Sie hat ___ Haare.", ["lange", "langen"], "lange", "Sie hat lang[e|p] Haare."],
    ["Alle ___ Kinder spielen draußen.", ["kleine", "kleinen"], "kleinen", "All[e|p] klein{en} Kinder spielen draußen."],
    ["Das Haus ist ___.", ["alt", "altes"], "alt", "Das Haus ist alt."],
    ["Das ist ein ___ Zimmer.", ["dunkeles", "dunkles"], "dunkles", "Das ist ein dunkl[es|n] Zimmer."],
    ["Wir haben zwei ___ Zimmer.", ["freie", "freien"], "freie", "Wir haben zwei frei[e|p] Zimmer."]
  ];
  var qBox = document.getElementById("quiz");
  if (qBox) QUIZ.forEach(function (q, i) {
    var box = el("div", "q"), line = el("p", "sentence", esc(q[0]).replace("___", '<span class="muted">___</span>'));
    var o = el("div", "opts"), f = el("p", "fb muted", esc(T.ui.pick));
    o.style.direction = "ltr";
    q[1].forEach(function (w) {
      var b = el("button", null, esc(w));
      b.type = "button";
      b.style.fontFamily = "var(--de)";
      b.addEventListener("click", function () {
        [].forEach.call(o.children, function (x) { x.classList.remove("wrong"); });
        if (w === q[2]) {
          b.classList.add("right");
          line.innerHTML = mark(q[3]);
          f.className = "fb";
          f.innerHTML = T.quizWhy[i] + '<br><span class="muted">' + esc(T.quizTr[i]) + "</span>";
        } else {
          b.classList.add("wrong");
          f.className = "fb muted";
          f.textContent = T.ui.tryAgain;
        }
      });
      o.appendChild(b);
    });
    box.appendChild(line); box.appendChild(o); box.appendChild(f);
    qBox.appendChild(box);
  });
})();
