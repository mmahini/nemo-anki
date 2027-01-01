/* Interactive parts of the "cases" topic (Nominativ / Akkusativ / Dativ),
 * shared by the fa and en pages. German data lives here once; each page sets
 * window.TOPIC with its own wording before loading this script:
 *   caseNames {N,A,D}, frameTr {N,A,D}, artNote {m,f,n,p}
 *   prepMean {prep: meaning}, prepTr {prep: translation | [wo, wohin]}
 *   groups {help, feel, give, for, all}, vmean {verb: meaning}, vtr {verb: translation}
 *   drillTr [], drillWhy [], quizTr [], quizWhy [], ui {…small labels}
 *
 * Example markup: {x} = dative (teal), [x] = accusative (orange).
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

  /* ---------- 1. Article builder ---------- */
  var NOUN = { m: ["Mann", "Mann", "Mann"], f: ["Frau", "Frau", "Frau"], n: ["Kind", "Kind", "Kind"], p: ["Kinder", "Kinder", "Kindern"] };
  var ART = {
    def: { m: ["der", "den", "dem"], f: ["die", "die", "der"], n: ["das", "das", "dem"], p: ["die", "die", "den"] },
    ein: { m: ["ein", "einen", "einem"], f: ["eine", "eine", "einer"], n: ["ein", "ein", "einem"], p: ["", "", ""] },
    kein: { m: ["kein", "keinen", "keinem"], f: ["keine", "keine", "keiner"], n: ["kein", "kein", "keinem"], p: ["keine", "keine", "keinen"] },
    mein: { m: ["mein", "meinen", "meinem"], f: ["meine", "meine", "meiner"], n: ["mein", "mein", "meinem"], p: ["meine", "meine", "meinen"] }
  };
  var GCLS = { m: "gM", f: "gF", n: "gN", p: "gP" };
  var artState = { g: "m", t: "def" };
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function drawArt() {
    var out = document.getElementById("artOut");
    if (!out) return;
    var g = artState.g, a = ART[artState.t][g], nn = NOUN[g];
    out.textContent = "";
    ["N", "A", "D"].forEach(function (c, i) {
      var art = a[i], noun = nn[i];
      // Mark what changed against the nominative: the article, and plural dative -n.
      var changed = art !== a[0];
      var artHtml = art ? '<b class="' + (changed ? "c" + c : GCLS[g]) + '">' + esc(art) + "</b> " : "";
      var nounHtml = noun !== nn[0] ? esc(nn[0]) + '<b class="cD">n</b>' : esc(noun);
      var np = artHtml + nounHtml;
      var line;
      if (c === "N") line = (art ? artHtml.replace(">" + esc(art) + "<", ">" + esc(cap(art)) + "<") + nounHtml : nounHtml) + (g === "p" ? " kommen." : " kommt.");
      else if (c === "A") line = "Ich sehe " + np + ".";
      else line = "Ich helfe " + np + ".";
      var row = el("div", "row");
      row.appendChild(el("span", "badge " + c, T.caseNames[c]));
      row.appendChild(el("span", "de", line));
      row.appendChild(el("span", "muted tr", esc(T.frameTr[c])));
      out.appendChild(row);
    });
    document.getElementById("artNote").innerHTML = T.artNote[g];
  }
  var gBox = document.getElementById("artGender"), tBox = document.getElementById("artType");
  if (gBox) {
    seg(gBox, [["m", "der Mann"], ["f", "die Frau"], ["n", "das Kind"], ["p", "die Kinder"]], function (v) { artState.g = v; drawArt(); }, 0);
    seg(tBox, [["def", "der / die / das"], ["ein", "ein"], ["kein", "kein"], ["mein", "mein"]], function (v) { artState.t = v; drawArt(); }, 0);
    drawArt();
  }

  /* ---------- 2. Prepositions ---------- */
  // [prep, D | A | W(two-way), example(s)]
  var PREP = [
    ["aus", "D", "Ich komme aus {dem} Iran."],
    ["bei", "D", "Ich wohne bei {meiner} Tante."],
    ["mit", "D", "Ich fahre mit {dem} Bus."],
    ["nach", "D", "Nach {dem} Essen gehen wir spazieren."],
    ["seit", "D", "Ich lerne seit {einem} Jahr Deutsch."],
    ["von", "D", "Das ist ein Geschenk von {meinem} Vater."],
    ["zu", "D", "Ich gehe {zum} Arzt."],
    ["ab", "D", "Ab {dem} ersten Mai arbeite ich hier."],
    ["außer", "D", "Außer {meinem} Bruder kommen alle."],
    ["gegenüber", "D", "Die Apotheke ist gegenüber {dem} Bahnhof."],
    ["durch", "A", "Wir gehen durch [den] Park."],
    ["für", "A", "Das Geschenk ist für [meine] Mutter."],
    ["gegen", "A", "Ich bin gegen [den] Plan."],
    ["ohne", "A", "Ich komme ohne [meinen] Sohn."],
    ["um", "A", "Wir sitzen um [den] Tisch."],
    ["bis", "A", "Bis [nächsten] Montag!"],
    ["an", "W", ["Das Bild hängt an {der} Wand.", "Ich hänge das Bild an [die] Wand."]],
    ["auf", "W", ["Das Buch liegt auf {dem} Tisch.", "Ich lege das Buch auf [den] Tisch."]],
    ["in", "W", ["Ich bin in {der} Küche.", "Ich gehe in [die] Küche."]],
    ["über", "W", ["Die Lampe hängt über {dem} Tisch.", "Ich hänge die Lampe über [den] Tisch."]],
    ["unter", "W", ["Der Hund schläft unter {dem} Tisch.", "Der Hund kriecht unter [den] Tisch."]],
    ["vor", "W", ["Das Auto steht vor {dem} Haus.", "Ich fahre das Auto vor [das] Haus."]],
    ["hinter", "W", ["Die Katze sitzt hinter {dem} Sofa.", "Die Katze springt hinter [das] Sofa."]],
    ["neben", "W", ["Die Lampe steht neben {dem} Bett.", "Ich stelle die Lampe neben [das] Bett."]],
    ["zwischen", "W", ["Die Bank steht zwischen {den} Bäumen.", "Ich stelle die Bank zwischen [die] Bäume."]]
  ];
  var pBox = document.getElementById("prepChips"), pOut = document.getElementById("prepOut");
  function showPrep(p) {
    var k = p[1], tr = T.prepTr[p[0]];
    pOut.textContent = "";
    var head = el("p", null, '<span class="de" style="font-size:1.1rem">' + esc(p[0]) + "</span> = " + esc(T.prepMean[p[0]]) + " &nbsp;" +
      (k === "W" ? '<span class="badge D">Dat</span> <span class="badge A">Akk</span>' : '<span class="badge ' + k + '">' + (k === "D" ? "Dat" : "Akk") + "</span>"));
    pOut.appendChild(head);
    var rows = el("div", "rows");
    var lines = k === "W" ? [["D", T.ui.wo, p[2][0], tr[0]], ["A", T.ui.wohin, p[2][1], tr[1]]] : [[k, "", p[2], tr]];
    lines.forEach(function (l) {
      var r = el("div", "row");
      r.appendChild(el("span", "badge " + l[0], l[1] || (l[0] === "D" ? "Dat" : "Akk")));
      r.appendChild(el("span", "de", mark(l[2])));
      r.appendChild(el("span", "muted tr", esc(l[3])));
      rows.appendChild(r);
    });
    pOut.appendChild(rows);
    [].forEach.call(pBox.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", b.dataset.p === p[0] ? "true" : "false"); });
  }
  if (pBox) {
    [["D", T.ui.datOnly], ["A", T.ui.akkOnly], ["W", T.ui.twoWay]].forEach(function (grp) {
      var wrap = el("div", null);
      wrap.appendChild(el("p", "muted", '<span class="badge ' + grp[0] + '">' + (grp[0] === "W" ? "Dat / Akk" : grp[0] === "D" ? "Dat" : "Akk") + "</span> " + esc(grp[1])));
      var chips = el("div", "seg");
      chips.style.marginTop = "6px";
      PREP.filter(function (p) { return p[1] === grp[0]; }).forEach(function (p) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = p[0];
        b.dataset.p = p[0];
        b.setAttribute("aria-pressed", "false");
        b.addEventListener("click", function () { showPrep(p); });
        chips.appendChild(b);
      });
      wrap.appendChild(chips);
      pBox.appendChild(wrap);
    });
    showPrep(PREP[2]);
  }

  /* ---------- 3. Dative verbs ---------- */
  // [verb, group, example]. help = doing something toward a person; feel = the
  // person experiences it (thing is the subject); give = person + thing;
  // for = optional dative, "for someone".
  var VERBS = [
    ["helfen", "help", "Kannst du {mir} helfen?"],
    ["danken", "help", "Ich danke {dir} für alles."],
    ["antworten", "help", "Bitte antworte {mir} bald."],
    ["gratulieren", "help", "Wir gratulieren {dir} zum Geburtstag."],
    ["zuhören", "help", "Hör {mir} bitte zu!"],
    ["zustimmen", "help", "Ich stimme {dir} zu."],
    ["widersprechen", "help", "Er widerspricht {seinem} Chef nie."],
    ["raten", "help", "Was rätst du {mir}?"],
    ["folgen", "help", "Bitte folgen Sie {mir}."],
    ["glauben", "help", "Ich glaube {dir} kein Wort."],
    ["vertrauen", "help", "Ich vertraue {meiner} Schwester."],
    ["verzeihen", "help", "Kannst du {mir} verzeihen?"],
    ["gehorchen", "help", "Der Hund gehorcht {dem} Kind."],
    ["dienen", "help", "Das Geld dient {einem} guten Zweck."],
    ["drohen", "help", "Er droht {dem} Nachbarn."],
    ["winken", "help", "Das Kind winkt {der} Oma."],
    ["begegnen", "help", "Gestern bin ich {meinem} Lehrer begegnet."],
    ["ausweichen", "help", "Er ist {dem} Auto ausgewichen."],
    ["zuschauen", "help", "Ich schaue {den} Kindern beim Spielen zu."],
    ["zusehen", "help", "Ich sehe {dir} gern beim Kochen zu."],
    ["kündigen", "help", "Die Firma hat {dem} Mitarbeiter gekündigt."],
    ["gefallen", "feel", "Die Wohnung gefällt {mir}."],
    ["schmecken", "feel", "Die Suppe schmeckt {mir}."],
    ["gehören", "feel", "Das Fahrrad gehört {meinem} Bruder."],
    ["passen", "feel", "Passt {dir} Montag um zehn?"],
    ["fehlen", "feel", "Du fehlst {mir}."],
    ["gelingen", "feel", "Der Kuchen ist {mir} gut gelungen."],
    ["genügen", "feel", "Eine Stunde genügt {mir}."],
    ["schaden", "feel", "Rauchen schadet {der} Gesundheit."],
    ["nützen", "feel", "Das nützt {mir} nichts."],
    ["einfallen", "feel", "Sein Name fällt {mir} nicht ein."],
    ["auffallen", "feel", "Der Fehler ist {mir} nicht aufgefallen."],
    ["leidtun", "feel", "Es tut {mir} leid."],
    ["wehtun", "feel", "Mein Rücken tut {mir} weh."],
    ["geschehen", "feel", "Was ist {dir} geschehen?"],
    ["passieren", "feel", "Was ist {dir} passiert?"],
    ["stehen", "feel", "Das Kleid steht {dir} gut."],
    ["geben", "give", "Gib {mir} [das] Salz, bitte."],
    ["schenken", "give", "Ich schenke {meiner} Mutter [einen] Schal."],
    ["bringen", "give", "Bring {mir} bitte [einen] Kaffee."],
    ["zeigen", "give", "Zeig {mir} [deine] Fotos!"],
    ["erklären", "give", "Kannst du {mir} [die] Regel erklären?"],
    ["sagen", "give", "Sag {mir} [die] Wahrheit."],
    ["schicken", "give", "Ich schicke {dir} [die] Adresse."],
    ["empfehlen", "give", "Ich empfehle {Ihnen} [den] Fisch."],
    ["erzählen", "give", "Erzähl {mir} [eine] Geschichte!"],
    ["leihen", "give", "Kannst du {mir} [dein] Fahrrad leihen?"],
    ["anbieten", "give", "Darf ich {Ihnen} [einen] Tee anbieten?"],
    ["reichen", "give", "Reich {mir} bitte [die] Butter."],
    ["wünschen", "give", "Ich wünsche {dir} [alles] Gute."],
    ["verbieten", "give", "Der Arzt verbietet {ihm} [den] Zucker."],
    ["vorstellen", "give", "Ich stelle {dir} [meinen] Freund vor."],
    ["vorschlagen", "give", "Ich schlage {dir} [einen] Spaziergang vor."],
    ["vorlesen", "give", "Lies {mir} [den] Brief vor!"],
    ["verschreiben", "give", "Die Ärztin verschreibt {mir} [ein] Medikament."],
    ["verheimlichen", "give", "Du verheimlichst {mir} [etwas]."],
    ["stehlen", "give", "Jemand hat {mir} [das] Handy gestohlen."],
    ["abnehmen", "give", "Ich nehme {dir} [die] Tasche ab."],
    ["kaufen", "for", "Ich kaufe {dir} [ein] Eis."],
    ["kochen", "for", "Ich koche {dir} [eine] Suppe."],
    ["machen", "for", "Ich mache {dir} [einen] Tee."],
    ["holen", "for", "Ich hole {mir} [ein] Glas Wasser."],
    ["bestellen", "for", "Ich bestelle {dir} [ein] Taxi."],
    ["reservieren", "for", "Reservieren Sie {uns} [einen] Tisch?"],
    ["mitbringen", "for", "Bringst du {mir} [etwas] mit?"],
    ["aufmachen", "for", "Ich mache {dir} [die] Tür auf."],
    ["aussuchen", "for", "Such {dir} [ein] Geschenk aus!"],
    ["schreiben", "for", "Schreib {mir} [eine] Nachricht!"],
    ["schicken", "for", null],
    ["malen", "for", "Malst du {mir} [ein] Bild?"],
    ["schneiden", "for", "Soll ich {dir} [ein] Stück Brot schneiden?"],
    ["merken", "for", "Ich merke {mir} [deine] Nummer."],
    ["mieten", "for", "Wir mieten {uns} [ein] Boot."],
    ["nehmen", "for", "Ich nehme {mir} [einen] Tag frei."],
    ["verraten", "give", "Verrat {mir} [das] Geheimnis!"],
    ["überweisen", "give", "Ich überweise {dir} [das] Geld."],
    ["beantworten", "for", "Beantworte {mir} [eine] Frage."],
    ["mitteilen", "give", "Teilen Sie {mir} [Ihre] Adresse mit."],
    ["liefern", "give", "Können Sie {mir} [das] Sofa liefern?"],
    ["bieten", "give", "Die Firma bietet {mir} [eine] Stelle."]
  ].filter(function (v) { return v[2] !== null; });
  var vList = document.getElementById("vlist"), vSearch = document.getElementById("vsearch"), vFilter = document.getElementById("vfilter"), vCount = document.getElementById("vcount");
  var vGroup = "all";
  function drawVerbs() {
    var q = (vSearch.value || "").trim().toLowerCase();
    vList.textContent = "";
    var n = 0;
    VERBS.forEach(function (v) {
      if (vGroup !== "all" && v[1] !== vGroup) return;
      var m = T.vmean[v[0]] || "";
      if (q && v[0].indexOf(q) < 0 && m.toLowerCase().indexOf(q) < 0) return;
      n++;
      var d = el("details", null);
      d.appendChild(el("summary", null, '<span class="de">' + esc(v[0]) + '</span><span class="muted">' + esc(m) + "</span>"));
      d.appendChild(el("p", "ex", mark(v[2])));
      d.appendChild(el("p", "muted tr", esc(T.vtr[v[0]] || "")));
      vList.appendChild(d);
    });
    vCount.textContent = T.ui.count.replace("{n}", n);
  }
  if (vList) {
    seg(vFilter, [["all", T.groups.all], ["help", T.groups.help], ["feel", T.groups.feel], ["give", T.groups.give], ["for", T.groups.for]], function (g) { vGroup = g; drawVerbs(); }, 0);
    vSearch.addEventListener("input", drawVerbs);
    drawVerbs();
  }

  /* ---------- 4. dich or dir? ---------- */
  var DRILL = [
    ["Ich helfe ___.", "dir"], ["Ich rufe ___ morgen an.", "dich"], ["Ich danke ___.", "dir"],
    ["Ich frage ___ etwas.", "dich"], ["Ich besuche ___ am Sonntag.", "dich"], ["Ich glaube ___.", "dir"],
    ["Ich gratuliere ___.", "dir"], ["Ich sehe ___ morgen.", "dich"], ["Ich höre ___ zu.", "dir"],
    ["Ich treffe ___ um acht.", "dich"], ["Das Bild gefällt ___ bestimmt.", "dir"], ["Ich liebe ___.", "dich"]
  ];
  var dBox = document.getElementById("drill");
  if (dBox) {
    var di = 0, score = 0, answered = false;
    var say = el("p", "say"), opts = el("div", "opts"), fb = el("p", "fb"), meta = el("div", "meta");
    var cnt = el("span", "muted"), next = el("button", "next", esc(T.ui.next));
    next.type = "button";
    meta.appendChild(cnt); meta.appendChild(next);
    dBox.appendChild(say); dBox.appendChild(opts); dBox.appendChild(fb); dBox.appendChild(meta);
    function drawDrill() {
      answered = false;
      var d = DRILL[di];
      say.innerHTML = esc(d[0]).replace("___", "<span class=\"muted\">___</span>");
      opts.textContent = "";
      fb.textContent = "";
      next.style.visibility = "hidden";
      cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", DRILL.length).replace("{s}", score);
      ["dich", "dir"].forEach(function (w) {
        var b = el("button", null, null);
        b.type = "button";
        b.textContent = w;
        b.addEventListener("click", function () {
          if (answered) return;
          answered = true;
          var ok = w === d[1];
          if (ok) score++;
          b.classList.add(ok ? "right" : "wrong");
          say.innerHTML = mark(d[0].replace("___", d[1] === "dir" ? "{dir}" : "[dich]"));
          fb.innerHTML = (ok ? "✓ " : "✗ ") + T.drillWhy[di] + '<br><span class="muted">' + esc(T.drillTr[di]) + "</span>";
          next.textContent = di === DRILL.length - 1 ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", DRILL.length).replace("{s}", score);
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

  /* ---------- 5. Self-check ---------- */
  var QUIZ = [
    ["Ich helfe ___ Mann.", ["den", "dem"], "dem"],
    ["Das Buch liegt auf ___ Tisch.", ["den", "dem"], "dem"],
    ["Ich lege das Buch auf ___ Tisch.", ["den", "dem"], "den"],
    ["Wir fahren mit ___ U-Bahn.", ["die", "der"], "der"],
    ["Das Geschenk ist für ___ Vater.", ["meinen", "meinem"], "meinen"],
    ["Die Jacke gefällt ___ .", ["mich", "mir"], "mir"],
    ["Ich frage ___ Lehrerin.", ["die", "der"], "die"],
    ["Ich wohne seit ___ Jahr hier.", ["ein", "einem"], "einem"],
    ["Er schenkt ___ Kindern Bücher.", ["die", "den"], "den"],
    ["___ Hund schläft.", ["Der", "Den"], "Der"]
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
