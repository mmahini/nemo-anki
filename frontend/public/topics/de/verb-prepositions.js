/* Interactive parts of the "verbs with prepositions" topic, shared by the fa
 * and en pages. German data lives here once; each page sets window.TOPIC with
 * its own wording before loading this script:
 *   groups {all, auf, an, ueber, vor, inunter, fixed}
 *   vmean {id: meaning}, vtr {id: translation}, vwhy {id: why this preposition and case}
 *   drillTr [], drillWhy [], quizTr [], quizWhy [], ui {…small labels}
 *
 * Example markup, as in the cases topic: {x} = dative (teal), [x] = accusative
 * (orange).
 */
(function () {
  var T = window.TOPIC;
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }
  function mark(s) {
    return esc(s).replace(/\{([^}]+)\}/g, '<b class="cD">$1</b>').replace(/\[([^\]]+)\]/g, '<b class="cA">$1</b>');
  }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function seg(box, items, onPick, start) {
    items.forEach(function (it, i) {
      var b = el("button", null, null);
      b.type = "button";
      b.textContent = it[1];
      b.setAttribute("aria-pressed", i === start ? "true" : "false");
      b.addEventListener("click", function () {
        [].forEach.call(box.children, function (x) { x.setAttribute("aria-pressed", "false"); });
        b.setAttribute("aria-pressed", "true");
        onPick(it[0]);
      });
      box.appendChild(b);
    });
  }
  function badge(c) { return '<span class="badge ' + c + '">' + (c === "D" ? "Dat" : "Akk") + "</span>"; }

  /* ---------- 1. Verb explorer ---------- */
  // [id, verb, preposition, case A|D, group, example]
  var VERBS = [
    ["warten-auf", "warten", "auf", "A", "auf", "Ich warte auf [den] Bus."],
    ["hoffen-auf", "hoffen", "auf", "A", "auf", "Wir hoffen auf [gutes] Wetter."],
    ["freuen-auf", "sich freuen", "auf", "A", "auf", "Ich freue mich auf [den] Urlaub."],
    ["achten-auf", "achten", "auf", "A", "auf", "Achte auf [den] Verkehr!"],
    ["aufpassen-auf", "aufpassen", "auf", "A", "auf", "Kannst du auf [das] Baby aufpassen?"],
    ["konzentrieren-auf", "sich konzentrieren", "auf", "A", "auf", "Ich konzentriere mich auf [die] Prüfung."],
    ["verlassen-auf", "sich verlassen", "auf", "A", "auf", "Du kannst dich auf [mich] verlassen."],
    ["vorbereiten-auf", "sich vorbereiten", "auf", "A", "auf", "Ich bereite mich auf [das] Gespräch vor."],
    ["reagieren-auf", "reagieren", "auf", "A", "auf", "Wie hat sie auf [die] Nachricht reagiert?"],
    ["antworten-auf", "antworten", "auf", "A", "auf", "Bitte antworte auf [meine] Frage."],
    ["verzichten-auf", "verzichten", "auf", "A", "auf", "Heute verzichte ich auf [den] Nachtisch."],
    ["bestehen-auf", "bestehen", "auf", "D", "auf", "Er besteht auf {seinem} Recht."],
    ["basieren-auf", "basieren", "auf", "D", "auf", "Der Film basiert auf {einer} wahren Geschichte."],

    ["denken-an", "denken", "an", "A", "an", "Ich denke oft an [dich]."],
    ["erinnern-an", "sich erinnern", "an", "A", "an", "Ich erinnere mich an [den] ersten Tag."],
    ["glauben-an", "glauben", "an", "A", "an", "Ich glaube an [dich]."],
    ["gewoehnen-an", "sich gewöhnen", "an", "A", "an", "Ich habe mich an [das] Wetter gewöhnt."],
    ["schreiben-an-A", "schreiben", "an", "A", "an", "Ich schreibe an [meine] Oma."],
    ["wenden-an", "sich wenden", "an", "A", "an", "Wenden Sie sich an [die] Rezeption."],
    ["arbeiten-an", "arbeiten", "an", "D", "an", "Ich arbeite an {dem} Projekt."],
    ["schreiben-an-D", "schreiben", "an", "D", "an", "Sie schreibt an {ihrem} Roman."],
    ["teilnehmen-an", "teilnehmen", "an", "D", "an", "Ich nehme an {dem} Kurs teil."],
    ["leiden-an", "leiden", "an", "D", "an", "Er leidet an {einer} Allergie."],
    ["zweifeln-an", "zweifeln", "an", "D", "an", "Ich zweifle an {seiner} Geschichte."],
    ["erkennen-an", "erkennen", "an", "D", "an", "Ich erkenne dich an {der} Stimme."],

    ["sprechen-ueber", "sprechen", "über", "A", "ueber", "Wir sprechen über [den] Film."],
    ["nachdenken-ueber", "nachdenken", "über", "A", "ueber", "Ich denke über [deine] Frage nach."],
    ["freuen-ueber", "sich freuen", "über", "A", "ueber", "Ich freue mich über [das] Geschenk."],
    ["aergern-ueber", "sich ärgern", "über", "A", "ueber", "Ich ärgere mich über [den] Lärm."],
    ["lachen-ueber", "lachen", "über", "A", "ueber", "Alle lachen über [den] Witz."],
    ["beschweren-ueber", "sich beschweren", "über", "A", "ueber", "Er beschwert sich über [das] Essen."],
    ["diskutieren-ueber", "diskutieren", "über", "A", "ueber", "Wir diskutieren über [die] Zukunft."],
    ["informieren-ueber", "sich informieren", "über", "A", "ueber", "Ich informiere mich über [den] Kurs."],
    ["wundern-ueber", "sich wundern", "über", "A", "ueber", "Ich wundere mich über [seine] Antwort."],

    ["angst-vor", "Angst haben", "vor", "D", "vor", "Sie hat Angst vor {dem} Hund."],
    ["fuerchten-vor", "sich fürchten", "vor", "D", "vor", "Das Kind fürchtet sich vor {der} Dunkelheit."],
    ["warnen-vor", "warnen", "vor", "D", "vor", "Ich warne [dich] vor {dem} Sturm."],
    ["schuetzen-vor", "schützen", "vor", "D", "vor", "Die Creme schützt vor {der} Sonne."],
    ["fliehen-vor", "fliehen", "vor", "D", "vor", "Sie sind vor {dem} Krieg geflohen."],
    ["ekeln-vor", "sich ekeln", "vor", "D", "vor", "Ich ekle mich vor {Spinnen}."],
    ["respekt-vor", "Respekt haben", "vor", "D", "vor", "Ich habe Respekt vor {meiner} Lehrerin."],

    ["verlieben-in", "sich verlieben", "in", "A", "inunter", "Sie hat sich in [ihn] verliebt."],
    ["einmischen-in", "sich einmischen", "in", "A", "inunter", "Misch dich nicht in [meine] Sachen ein!"],
    ["leiden-unter", "leiden", "unter", "D", "inunter", "Viele leiden unter {dem} Stress."],

    ["sprechen-mit", "sprechen", "mit", "D", "fixed", "Ich spreche mit {meiner} Mutter."],
    ["aufhoeren-mit", "aufhören", "mit", "D", "fixed", "Er hört mit {dem} Rauchen auf."],
    ["anfangen-mit", "anfangen", "mit", "D", "fixed", "Wir fangen mit {der} Arbeit an."],
    ["traeumen-von", "träumen", "von", "D", "fixed", "Ich träume von {einem} Haus am Meer."],
    ["erzaehlen-von", "erzählen", "von", "D", "fixed", "Erzähl {mir} von {der} Reise!"],
    ["abhaengen-von", "abhängen", "von", "D", "fixed", "Das hängt {vom} Wetter ab."],
    ["halten-von", "halten", "von", "D", "fixed", "Was hältst du von {dem} Plan?"],
    ["fragen-nach", "fragen", "nach", "D", "fixed", "Er fragt nach {dem} Weg."],
    ["suchen-nach", "suchen", "nach", "D", "fixed", "Wir suchen nach {einer} Lösung."],
    ["riechen-nach", "riechen", "nach", "D", "fixed", "Hier riecht es nach {Kaffee}."],
    ["interessieren-fuer", "sich interessieren", "für", "A", "fixed", "Ich interessiere mich für [Musik]."],
    ["bedanken-fuer", "sich bedanken", "für", "A", "fixed", "Ich bedanke mich für [die] Hilfe."],
    ["entscheiden-fuer", "sich entscheiden", "für", "A", "fixed", "Ich entscheide mich für [das] rote Kleid."],
    ["bitten-um", "bitten", "um", "A", "fixed", "Ich bitte [dich] um [einen] Gefallen."],
    ["kuemmern-um", "sich kümmern", "um", "A", "fixed", "Sie kümmert sich um [die] Kinder."],
    ["gehen-um", "es geht", "um", "A", "fixed", "Es geht um [die] Zukunft."],
    ["gratulieren-zu", "gratulieren", "zu", "D", "fixed", "Ich gratuliere {dir} {zum} Geburtstag."],
    ["einladen-zu", "einladen", "zu", "D", "fixed", "Ich lade [dich] {zur} Party ein."],
    ["bestehen-aus", "bestehen", "aus", "D", "fixed", "Der Tisch besteht aus {Holz}."]
  ];
  // The printable sheet (scripts/sheets/) only needs the data.
  if (window.TOPIC_SHEET) { window.TOPIC_SHEET({ verbs: VERBS }); return; }
  // A small sign for each picture, shown next to the reason.
  var SIGN = { auf: "→◎", an: "→▏", "über": "⌒", vor: "●▮", "in": "↘", unter: "▼" };
  function sign(p) { return SIGN[p] || "📌"; }
  function why(v) {
    return '<p class="why"><span class="sign" aria-hidden="true">' + sign(v[2]) + "</span> " + (T.vwhy[v[0]] || "") + "</p>";
  }
  function head(v) { return esc(v[1]) + ' <b class="c' + v[3] + '">' + esc(v[2]) + "</b>"; }
  function shuffle(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; } return a; }

  var vList = document.getElementById("vlist"), vSearch = document.getElementById("vsearch"), vFilter = document.getElementById("vfilter"), vCount = document.getElementById("vcount");
  var vMode = document.getElementById("vmode"), vPrac = document.getElementById("vprac"), vListWrap = document.getElementById("vlistwrap");
  var vGroup = "all", mode = "list";
  function inGroup(v) { return vGroup === "all" || v[4] === vGroup; }
  function drawVerbs() {
    var q = (vSearch.value || "").trim().toLowerCase();
    vList.textContent = "";
    var n = 0;
    VERBS.forEach(function (v) {
      if (!inGroup(v)) return;
      var m = T.vmean[v[0]] || "";
      var label = v[1] + " " + v[2];
      if (q && label.toLowerCase().indexOf(q) < 0 && m.toLowerCase().indexOf(q) < 0) return;
      n++;
      var d = el("details", null);
      d.appendChild(el("summary", null, '<span class="de">' + head(v) + "</span>" + badge(v[3]) + '<span class="muted">' + esc(m) + "</span>"));
      d.appendChild(el("div", null, why(v)));
      d.appendChild(el("p", "ex", mark(v[5])));
      d.appendChild(el("p", "muted tr", esc(T.vtr[v[0]] || "")));
      vList.appendChild(d);
    });
    vCount.textContent = T.ui.count.replace("{n}", n);
  }

  /* Practice cards: see the verb, pick the preposition, then the case; the
   * card then shows the picture behind both. Uses the current filter. */
  var deck = [], pi = 0, pScore = 0;
  var CORE = ["auf", "an", "über", "vor"], TRAPS = ["für", "von", "mit", "in"];
  function newDeck() { deck = shuffle(VERBS.filter(inGroup)); pi = 0; pScore = 0; drawCard(); }
  function drawCard() {
    vPrac.textContent = "";
    if (!deck.length) return;
    var v = deck[pi], step = 1, prepOk = false;
    var card = el("div", "drill pcard");
    var meta = el("div", "meta"), cnt = el("span", "muted"), next = el("button", "next", esc(T.ui.next));
    next.type = "button";
    next.style.visibility = "hidden";
    var say = el("p", "say", esc(v[1]) + ' <span class="muted">___</span>');
    var mean = el("p", "muted pmean", esc(T.vmean[v[0]] || ""));
    var ask = el("p", "pask", esc(T.ui.askPrep));
    var opts = el("div", "opts");
    var out = el("div", "pout");
    function count() { cnt.textContent = T.ui.drillCount.replace("{i}", pi + 1).replace("{n}", deck.length).replace("{s}", pScore); }
    function buttons(list, answer, onDone) {
      opts.textContent = "";
      list.forEach(function (w) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = w[1];
        b.addEventListener("click", function () {
          if (opts.dataset.done) return;
          opts.dataset.done = "1";
          var ok = w[0] === answer;
          b.classList.add(ok ? "right" : "wrong");
          if (!ok) [].forEach.call(opts.children, function (x, k) { if (list[k][0] === answer) x.classList.add("right"); });
          onDone(ok);
        });
        opts.appendChild(b);
      });
      delete opts.dataset.done;
    }
    var pool = shuffle(CORE.concat(TRAPS).filter(function (p) { return p !== v[2]; })).slice(0, 3);
    buttons(shuffle(pool.concat([v[2]])).map(function (p) { return [p, p]; }), v[2], function (ok) {
      prepOk = ok;
      say.innerHTML = head(v) + ' <span class="muted">+ ?</span>';
      setTimeout(function () {
        ask.textContent = T.ui.askCase;
        buttons([["A", "Akk"], ["D", "Dat"]], v[3], function (ok2) {
          if (prepOk && ok2) pScore++;
          say.innerHTML = head(v) + " " + badge(v[3]);
          ask.textContent = prepOk && ok2 ? T.ui.bothRight : T.ui.notQuite;
          out.innerHTML = why(v) + '<p class="ex">' + mark(v[5]) + '</p><p class="muted tr">' + esc(T.vtr[v[0]] || "") + "</p>";
          next.textContent = pi === deck.length - 1 ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          count();
        });
      }, 450);
    });
    next.addEventListener("click", function () {
      if (pi === deck.length - 1) { newDeck(); return; }
      pi++;
      drawCard();
    });
    meta.appendChild(cnt); meta.appendChild(next);
    card.appendChild(say); card.appendChild(mean); card.appendChild(ask); card.appendChild(opts); card.appendChild(out); card.appendChild(meta);
    vPrac.appendChild(card);
    count();
  }
  function showMode() {
    vListWrap.hidden = mode !== "list";
    vPrac.hidden = mode !== "cards";
    if (mode === "cards") newDeck(); else drawVerbs();
  }
  if (vList) {
    seg(vMode, [["list", T.ui.modeList], ["cards", T.ui.modeCards]], function (m) { mode = m; showMode(); }, 0);
    seg(vFilter, [["all", T.groups.all], ["auf", T.groups.auf], ["an", T.groups.an], ["ueber", T.groups.ueber], ["vor", T.groups.vor], ["inunter", T.groups.inunter], ["fixed", T.groups.fixed]], function (g) { vGroup = g; showMode(); }, 0);
    vSearch.addEventListener("input", drawVerbs);
    drawVerbs();
  }

  /* ---------- 2. Which preposition? ---------- */
  // [sentence, options, answer, the answer marked up]
  var DRILL = [
    ["Ich warte ___ dich.", ["für", "auf", "an"], "auf", "Ich warte auf [dich]."],
    ["Ich denke oft ___ meine Oma.", ["über", "von", "an"], "an", "Ich denke oft an [meine] Oma."],
    ["Wir sprechen ___ den Film.", ["über", "auf", "vor"], "über", "Wir sprechen über [den] Film."],
    ["Sie hat Angst ___ dem Hund.", ["von", "vor", "auf"], "vor", "Sie hat Angst vor {dem} Hund."],
    ["Bald ist Freitag! Ich freue mich ___ das Wochenende.", ["über", "an", "auf"], "auf", "Ich freue mich auf [das] Wochenende."],
    ["Danke! Ich freue mich sehr ___ dein Geschenk.", ["auf", "über", "an"], "über", "Ich freue mich sehr über [dein] Geschenk."],
    ["Er arbeitet ___ einem neuen Buch.", ["an", "auf", "mit"], "an", "Er arbeitet an {einem} neuen Buch."],
    ["Ich interessiere mich ___ Musik.", ["an", "für", "über"], "für", "Ich interessiere mich für [Musik]."],
    ["Kannst du ___ die Kinder aufpassen?", ["für", "an", "auf"], "auf", "Kannst du auf [die] Kinder aufpassen?"],
    ["Erinnerst du dich ___ unseren ersten Tag?", ["an", "über", "von"], "an", "Erinnerst du dich an [unseren] ersten Tag?"],
    ["Viele leiden ___ dem Stress.", ["vor", "unter", "über"], "unter", "Viele leiden unter {dem} Stress."],
    ["Sie hat sich ___ ihn verliebt.", ["mit", "an", "in"], "in", "Sie hat sich in [ihn] verliebt."],
    ["Ich bitte dich ___ Hilfe.", ["für", "um", "nach"], "um", "Ich bitte [dich] um [Hilfe]."],
    ["Ich warne dich ___ dem Sturm.", ["von", "über", "vor"], "vor", "Ich warne [dich] vor {dem} Sturm."]
  ];
  var dBox = document.getElementById("drill");
  if (dBox) {
    var di = 0, score = 0, answered = false;
    var say = el("p", "say"), opts = el("div", "opts"), fb = el("p", "fb"), meta = el("div", "meta");
    var cnt = el("span", "muted"), next = el("button", "next", esc(T.ui.next));
    next.type = "button";
    meta.appendChild(cnt); meta.appendChild(next);
    dBox.appendChild(say); dBox.appendChild(opts); dBox.appendChild(fb); dBox.appendChild(meta);
    function count() { cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", DRILL.length).replace("{s}", score); }
    function drawDrill() {
      answered = false;
      var d = DRILL[di];
      say.innerHTML = esc(d[0]).replace("___", '<span class="muted">___</span>');
      opts.textContent = "";
      fb.textContent = "";
      next.style.visibility = "hidden";
      count();
      d[1].forEach(function (w) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = w;
        b.addEventListener("click", function () {
          if (answered) return;
          answered = true;
          var ok = w === d[2];
          if (ok) score++;
          b.classList.add(ok ? "right" : "wrong");
          if (!ok) [].forEach.call(opts.children, function (x) { if (x.textContent === d[2]) x.classList.add("right"); });
          say.innerHTML = mark(d[3]);
          fb.innerHTML = (ok ? "✓ " : "✗ ") + T.drillWhy[di] + '<br><span class="muted">' + esc(T.drillTr[di]) + "</span>";
          next.textContent = di === DRILL.length - 1 ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          count();
        });
        opts.appendChild(b);
      });
    }
    next.addEventListener("click", function () {
      if (di === DRILL.length - 1) { di = 0; score = 0; } else di++;
      drawDrill();
    });
    drawDrill();
  }

  /* ---------- 3. Self-check: which case? ---------- */
  var QUIZ = [
    ["Ich denke an ___ Urlaub.", ["den", "dem"], "den"],
    ["Ich arbeite an ___ Projekt.", ["das", "dem"], "dem"],
    ["Wir warten auf ___ Zug.", ["den", "dem"], "den"],
    ["Sie hat Angst vor ___ Prüfung.", ["die", "der"], "der"],
    ["Wir sprechen über ___ Problem.", ["das", "dem"], "das"],
    ["Der Film basiert auf ___ wahren Geschichte.", ["eine", "einer"], "einer"],
    ["Ich nehme an ___ Kurs teil.", ["den", "dem"], "dem"],
    ["Ich habe mich an ___ Wetter gewöhnt.", ["das", "dem"], "das"],
    ["Ich spreche mit ___ Chef.", ["den", "dem"], "dem"],
    ["Ich interessiere mich für ___ Politik.", ["die", "der"], "die"]
  ];
  var qBox = document.getElementById("quiz");
  if (qBox) {
    QUIZ.forEach(function (q, i) {
      var box = el("div", "q");
      box.appendChild(el("p", "de", esc(q[0]).replace("___", '<span class="muted">___</span>')));
      var o = el("div", "opts");
      o.style.direction = "ltr";
      var f = el("p", "fb muted", esc(T.ui.pick));
      q[1].forEach(function (w) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = w;
        b.style.fontFamily = "var(--de)";
        b.addEventListener("click", function () {
          [].forEach.call(o.children, function (x) { x.classList.remove("wrong"); });
          if (w === q[2]) {
            b.classList.add("right");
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
      box.appendChild(o);
      box.appendChild(f);
      qBox.appendChild(box);
    });
  }
})();
