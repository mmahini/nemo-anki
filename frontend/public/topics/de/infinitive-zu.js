/* Interactive parts of the "zu + infinitive" topic, shared by the fa and en
 * pages. German data lives here once; each page sets window.TOPIC with:
 *   first {key: [label note, translation]}   the opener lab
 *   formWhy {plain, sep, insep, two}, formTr {verb}   the form lab
 *   items {id: [meaning, why, translation]}  the reference list
 *   groups {adj, verb, noun, link, none}     filter labels
 *   drillWhy [], drillTr [], quizWhy [], quizTr [], ui {…small labels}
 *
 * Example markup: {x} = the hook (zu, um, ohne, statt; amber),
 * [x] = a verb (red), |x| = separable prefix (purple).
 */
(function () {
  var T = window.TOPIC;
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }
  function mark(s) {
    return esc(s).replace(/\{([^}]+)\}/g, '<b class="c0">$1</b>').replace(/\[([^\]]+)\]/g, '<b class="c2">$1</b>').replace(/\|([^|]+)\|/g, '<b class="ppP">$1</b>');
  }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function shuffle(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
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
    onPick(items[0][0]);
  }

  /* ---------- 1. Opener lab: same action, different first part ---------- */
  // key: [button, sentence]
  var FIRST = {
    versuche: ["Ich versuche …", "Ich versuche, mehr Deutsch {zu} [sprechen]."],
    muss: ["Ich muss …", "Ich muss mehr Deutsch [sprechen]."],
    wichtig: ["Es ist wichtig …", "Es ist wichtig, mehr Deutsch {zu} [sprechen]."],
    lust: ["Ich habe Lust …", "Ich habe Lust, mehr Deutsch {zu} [sprechen]."],
    werde: ["Ich werde …", "Ich werde mehr Deutsch [sprechen]."],
    um: ["Ich mache den Kurs …", "Ich mache den Kurs, {um} mehr Deutsch {zu} [sprechen]."],
    dass: ["Ich möchte … du", "Ich möchte, dass du mehr Deutsch [sprichst]."]
  };
  var fOut = document.getElementById("firstOut");
  seg(document.getElementById("firstPick"), Object.keys(FIRST).map(function (k) { return [k, FIRST[k][0]]; }), function (k) {
    fOut.innerHTML = '<p class="ex big">' + mark(FIRST[k][1]) + '</p><p class="muted tr">' + esc(T.first[k][1]) + '</p><div class="why">' + T.first[k][0] + "</div>";
  });

  /* ---------- 2. Form lab: where does zu sit? ---------- */
  // [verb, kind, zu-form]
  var FORMS = [
    ["üben", "plain", "{zu} [üben]"], ["anrufen", "sep", "|an|{zu}[rufen]"], ["aufstehen", "sep", "|auf|{zu}[stehen]"],
    ["verstehen", "insep", "{zu} [verstehen]"], ["einkaufen", "sep", "|ein|{zu}[kaufen]"], ["bezahlen", "insep", "{zu} [bezahlen]"],
    ["zuhören", "sep", "|zu|{zu}[hören]"], ["zurückkommen", "sep", "|zurück|{zu}[kommen]"], ["sein", "plain", "{zu} [sein]"],
    ["spazieren gehen", "two", "spazieren {zu} [gehen]"]
  ];
  var oOut = document.getElementById("formOut");
  seg(document.getElementById("formPick"), FORMS.map(function (f, i) { return [i, f[0]]; }), function (i) {
    var f = FORMS[i];
    oOut.innerHTML = '<p class="ex big center">' + esc(f[0]) + " → " + mark(f[2]) + '</p><p class="muted tr center">' + esc(T.formTr[f[0]]) + '</p><div class="why">' + T.formWhy[f[1]] + "</div>";
  });

  /* ---------- 3. Reference list ---------- */
  // [id, opener as shown, group, example]
  var ITEMS = [
    ["wichtig", "es ist wichtig", "adj", "Es ist wichtig, regelmäßig {zu} [üben]."],
    ["schwer", "es ist schwer", "adj", "Es ist schwer, so früh |auf|{zu}[stehen]."],
    ["schoen", "es ist schön", "adj", "Es ist schön, dich |wieder|{zu}[sehen]."],
    ["moeglich", "es ist möglich", "adj", "Es ist möglich, online {zu} [bezahlen]."],
    ["verboten", "es ist verboten", "adj", "Es ist verboten, hier {zu} [rauchen]."],
    ["gesund", "es ist gesund", "adj", "Es ist gesund, viel Wasser {zu} [trinken]."],
    ["versuchen", "versuchen", "verb", "Ich versuche, mehr {zu} [lesen]."],
    ["anfangen", "anfangen", "verb", "Ich fange an, Deutsch {zu} [lernen]."],
    ["aufhoeren", "aufhören", "verb", "Er hat aufgehört {zu} [rauchen]."],
    ["vergessen", "vergessen", "verb", "Ich habe vergessen, dich |an|{zu}[rufen]."],
    ["hoffen", "hoffen", "verb", "Ich hoffe, dich bald {zu} [sehen]."],
    ["planen", "planen", "verb", "Wir planen, im Sommer nach Wien {zu} [fahren]."],
    ["vorhaben", "vorhaben", "verb", "Ich habe vor, morgen |ein|{zu}[kaufen]."],
    ["versprechen", "versprechen", "verb", "Sie verspricht, pünktlich {zu} [kommen]."],
    ["freuen", "sich freuen", "verb", "Ich freue mich, Sie |kennen|{zu}[lernen]."],
    ["bitten", "jemanden bitten", "verb", "Ich bitte dich, leise {zu} [sein]."],
    ["empfehlen", "jemandem empfehlen", "verb", "Der Arzt empfiehlt mir, mehr {zu} [schlafen]."],
    ["brauchen", "nicht brauchen", "verb", "Du brauchst heute nicht {zu} [kochen]."],
    ["zeit", "Zeit haben", "noun", "Ich habe keine Zeit, jeden Tag {zu} [kochen]."],
    ["lust", "Lust haben", "noun", "Hast du Lust, ins Kino {zu} [gehen]?"],
    ["angst", "Angst haben", "noun", "Ich habe Angst, einen Fehler {zu} [machen]."],
    ["probleme", "Probleme haben", "noun", "Ich habe Probleme, ihn {zu} [verstehen]."],
    ["moeglichkeit", "die Möglichkeit haben", "noun", "Hier hast du die Möglichkeit, Deutsch {zu} [sprechen]."],
    ["idee", "eine gute Idee", "noun", "Es ist eine gute Idee, ein Taxi {zu} [nehmen]."],
    ["um", "um … zu", "link", "Ich lerne Deutsch, {um} in Berlin {zu} [arbeiten]."],
    ["ohne", "ohne … zu", "link", "Er geht, {ohne} etwas {zu} [sagen]."],
    ["statt", "statt … zu", "link", "{Statt} {zu} [lernen], schläft er."],
    ["muessen", "müssen", "none", "Ich muss heute [arbeiten]."],
    ["koennen", "können", "none", "Ich kann gut [schwimmen]."],
    ["moechten", "möchten", "none", "Ich möchte einen Kaffee [trinken]."],
    ["werden", "werden", "none", "Ich werde dich morgen [anrufen]."],
    ["gehen", "gehen", "none", "Wir gehen heute [einkaufen]."],
    ["hoeren", "sehen, hören", "none", "Ich höre dich [singen]."],
    ["lassen", "lassen", "none", "Ich lasse mein Auto [reparieren]."],
    ["bleiben", "bleiben", "none", "Bleib bitte [sitzen]!"]
  ];
  var list = document.getElementById("vlist"), search = document.getElementById("vsearch"), count = document.getElementById("vcount"), group = "all";
  function draw() {
    var q = search.value.trim().toLowerCase(), n = 0;
    list.textContent = "";
    ITEMS.forEach(function (v) {
      var t = T.items[v[0]];
      if (group !== "all" && v[2] !== group) return;
      if (q && (v[1] + " " + t[0]).toLowerCase().indexOf(q) < 0) return;
      n++;
      list.appendChild(el("details", null, '<summary><b class="de">' + esc(v[1]) + '</b> <span class="mean">' + esc(t[0]) + "</span></summary>" +
        '<div class="why">' + t[1] + '</div><p class="ex">' + mark(v[3]) + '</p><p class="muted tr">' + esc(t[2]) + "</p>"));
    });
    count.textContent = T.ui.count.replace("{n}", n);
  }
  seg(document.getElementById("vfilter"), ["all", "adj", "verb", "noun", "link", "none"].map(function (g) { return [g, g === "all" ? T.ui.all : T.groups[g]]; }), function (g) { group = g; draw(); });
  search.addEventListener("input", draw);

  /* ---------- 4. Drill ---------- */
  // [sentence, options, answer, full sentence marked up]
  var DRILL = [
    ["Ich muss morgen früh ___.", ["aufstehen", "aufzustehen"], "aufstehen", "Ich muss morgen früh [aufstehen]."],
    ["Ich versuche, morgen früh ___.", ["aufzustehen", "zu aufstehen", "aufstehen"], "aufzustehen", "Ich versuche, morgen früh |auf|{zu}[stehen]."],
    ["Es ist wichtig, regelmäßig ___.", ["zu üben", "üben"], "zu üben", "Es ist wichtig, regelmäßig {zu} [üben]."],
    ["Kannst du mir bitte ___?", ["zu helfen", "helfen"], "helfen", "Kannst du mir bitte [helfen]?"],
    ["Hast du Lust, heute Abend ___?", ["ausgehen", "zu ausgehen", "auszugehen"], "auszugehen", "Hast du Lust, heute Abend |aus|{zu}[gehen]?"],
    ["Ich habe vergessen, Brot ___.", ["kaufen", "zu kaufen"], "zu kaufen", "Ich habe vergessen, Brot {zu} [kaufen]."],
    ["Wir gehen heute ___.", ["schwimmen", "zu schwimmen"], "schwimmen", "Wir gehen heute [schwimmen]."],
    ["Es ist schwer, ihn ___.", ["verzustehen", "zu verstehen", "verstehen"], "zu verstehen", "Es ist schwer, ihn {zu} [verstehen]."],
    ["Ich lerne Deutsch, ___ in Wien zu studieren.", ["für", "um", "dass"], "um", "Ich lerne Deutsch, {um} in Wien {zu} [studieren]."],
    ["Er ist gegangen, ___ etwas zu sagen.", ["ohne", "dass", "nicht"], "ohne", "Er ist gegangen, {ohne} etwas {zu} [sagen]."],
    ["Ich lasse mein Handy ___.", ["zu reparieren", "reparieren"], "reparieren", "Ich lasse mein Handy [reparieren]."],
    ["Ich freue mich, dich ___.", ["wiederzusehen", "zu wiedersehen", "wiedersehen"], "wiederzusehen", "Ich freue mich, dich |wieder|{zu}[sehen]."]
  ];
  var box = document.getElementById("drill"), deck, di, score, answered;
  var say = el("p", "say"), opts = el("div", "opts"), fb = el("p", "fb"), meta = el("div", "meta"), cnt = el("span", "muted"), next = el("button", "next");
  next.type = "button";
  meta.appendChild(cnt); meta.appendChild(next);
  [say, opts, fb, meta].forEach(function (x) { box.appendChild(x); });
  function tally() { cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", deck.length).replace("{s}", score); }
  function start() { deck = shuffle(DRILL.map(function (d, i) { return i; })); di = 0; score = 0; ask(); }
  function ask() {
    var k = deck[di], d = DRILL[k];
    answered = false;
    say.innerHTML = esc(d[0]).replace("___", '<span class="muted">___</span>');
    opts.textContent = ""; fb.textContent = "";
    next.style.visibility = "hidden";
    tally();
    d[1].forEach(function (w) {
      var b = el("button");
      b.type = "button";
      b.textContent = w;
      b.addEventListener("click", function () {
        if (answered) return;
        answered = true;
        var ok = w === d[2], last = di === deck.length - 1;
        if (ok) score++;
        b.classList.add(ok ? "right" : "wrong");
        if (!ok) [].forEach.call(opts.children, function (x) { if (x.textContent === d[2]) x.classList.add("right"); });
        say.innerHTML = mark(d[3]);
        fb.innerHTML = (ok ? "✓ " : "✗ ") + T.drillWhy[k] + '<br><span class="muted">' + esc(T.drillTr[k]) + "</span>" +
          (last ? "<br><strong>" + esc(T.ui.final.replace("{s}", score).replace("{n}", deck.length)) + "</strong>" : "");
        next.textContent = last ? T.ui.again : T.ui.next;
        next.style.visibility = "visible";
        tally();
      });
      opts.appendChild(b);
    });
  }
  next.addEventListener("click", function () { if (di === deck.length - 1) start(); else { di++; ask(); } });
  start();

  /* ---------- 5. Self-check ---------- */
  // [right, wrong]
  var QUIZ = [
    ["Ich hoffe, dass du bald [kommst].", "Ich hoffe, du bald zu kommen."],
    ["Ich will Deutsch [lernen].", "Ich will Deutsch zu lernen."],
    ["Ich habe keine Zeit, das Zimmer |auf|{zu}[räumen].", "Ich habe keine Zeit, das Zimmer zu aufräumen."],
    ["Ich bin hier, {um} Deutsch {zu} [lernen].", "Ich bin hier, für Deutsch lernen."],
    ["Es ist wichtig, jeden Tag {zu} [üben].", "Es ist wichtig, zu üben jeden Tag."],
    ["Ich hoffe, dich bald {zu} [sehen].", "Ich hoffe, ich dich bald zu sehen."],
    ["Ich versuche, dich {zu} [verstehen].", "Ich versuche, dich verzustehen."],
    ["Ich erkläre es noch einmal, damit du es [verstehst].", "Ich erkläre es noch einmal, um du es zu verstehen."]
  ];
  var quiz = document.getElementById("quiz");
  QUIZ.forEach(function (q, i) {
    var card = el("div", "q"), o = el("div", "opts qopts"), f = el("p", "fb muted", esc(T.ui.pick));
    shuffle([0, 1]).forEach(function (k) {
      var b = el("button", null, k === 0 ? mark(q[0]).replace(/<\/?b[^>]*>/g, "") : esc(q[1]));
      b.type = "button";
      b.addEventListener("click", function () {
        [].forEach.call(o.children, function (x) { x.classList.remove("wrong"); });
        if (k === 0) {
          b.classList.add("right");
          b.innerHTML = mark(q[0]);
          f.className = "fb";
          f.innerHTML = "✓ " + T.quizWhy[i] + '<br><span class="muted">' + esc(T.quizTr[i]) + "</span>";
        } else {
          b.classList.add("wrong");
          f.className = "fb muted";
          f.textContent = T.ui.tryAgain;
        }
      });
      o.appendChild(b);
    });
    card.appendChild(el("p", null, esc(T.ui.which)));
    card.appendChild(o); card.appendChild(f);
    quiz.appendChild(card);
  });
})();
