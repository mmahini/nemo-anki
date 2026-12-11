/* Interactive parts of the "sentence frame" topic, shared by the fa and en
 * pages. The German examples live here once; each page supplies its own
 * wording in window.TOPIC before loading this script:
 *   labels  — the five slot labels
 *   notes   — {K, A, S} explanation shown under the frame
 *   opts    — [[key, label] × 3] answer buttons for the self-check
 *   quiz    — [[word, clue(html), answerKey, explanation(html)], …]
 *   pick, wrong — feedback strings
 *   mean    — {connector: meaning}, for every connector on the page
 *   trans   — {connector: translation of its lab sentence}
 *   glossTitles — {K, A, S} headings for the glossary
 * K = linker (position 0), A = adverb (position 1), S = subordinator (verb last).
 */
(function () {
  var T = window.TOPIC;
  // [connector, kind, first clause, Vorfeld, left bracket, middle, right bracket]
  var D = [
    ["und", "K", "Ich koche,", "du", "rufst", "Oma", "an"],
    ["aber", "K", "Ich habe Zeit,", "ich", "rufe", "ihn heute nicht", "an"],
    ["oder", "K", "Wir bleiben zu Hause,", "wir", "gehen", "heute", "aus"],
    ["denn", "K", "Ich rufe später an,", "ich", "steige", "gerade", "ein"],
    ["sondern", "K", "Er schreibt nicht,", "er", "ruft", "mich", "an"],
    ["dann", "A", "Ich esse noch,", "", "rufe", "ich dich", "an"],
    ["deshalb", "A", "Ich habe eine Frage,", "", "rufe", "ich dich", "an"],
    ["trotzdem", "A", "Es ist spät,", "", "rufe", "ich ihn", "an"],
    ["danach", "A", "Wir essen,", "", "gehen", "wir", "aus"],
    ["sonst", "A", "Beeil dich,", "", "fährt", "der Zug", "ab"],
    ["dass", "S", "Ich hoffe,", "", "", "du mich", "anrufst"],
    ["weil", "S", "Ich bin froh,", "", "", "du mich", "anrufst"],
    ["wenn", "S", "Ich freue mich,", "", "", "du mich", "anrufst"],
    ["ob", "S", "Ich weiß nicht,", "", "", "er heute", "anruft"],
    ["obwohl", "S", "Er steht früh auf,", "", "", "er spät ins Bett", "geht"],
    ["damit", "S", "Hier ist meine Nummer,", "", "", "du mich", "anrufst"]
  ];
  var COLOR = { K: "var(--k0)", A: "var(--vf)", S: "var(--kl)" };
  // Every connector on the page, by slot — the glossary is built from this.
  var GLOSS = [
    ["K", ["und", "aber", "oder", "denn", "sondern", "doch"]],
    ["A", ["dann", "danach", "vorher", "deshalb", "daher", "also", "trotzdem", "jedoch", "dennoch", "außerdem", "auch", "sonst", "dafür", "dazu"]],
    ["S", ["dass", "ob", "weil", "da", "wenn", "falls", "obwohl", "während", "als", "bevor", "nachdem", "damit", "um … zu"]]
  ];
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }

  var chips = document.getElementById("chips"),
    frame = document.getElementById("labFrame"),
    pre = document.getElementById("labPre"),
    out = document.getElementById("labSentence"),
    tr = document.getElementById("labTrans"),
    mean = document.getElementById("labMean"),
    note = document.getElementById("labNote");

  function slot(cls, i, w) {
    var d = document.createElement("div");
    d.className = "slot " + (w ? cls : "off");
    var a = document.createElement("span");
    a.className = "lab";
    a.textContent = T.labels[i];
    var b = document.createElement("span");
    b.className = "w";
    b.textContent = w || "—";
    d.appendChild(a);
    d.appendChild(b);
    return d;
  }

  function show(r) {
    var k = r[1], w = r[0], cells;
    if (k === "K") cells = [w, r[3], r[4], r[5], r[6]];
    else if (k === "A") cells = ["", w, r[4], r[5], r[6]];
    else cells = ["", "", w, r[5], r[6]];
    frame.textContent = "";
    frame.appendChild(slot("s0", 0, cells[0]));
    frame.appendChild(slot("s1", 1, cells[1]));
    frame.appendChild(slot("s2", 2, cells[2]));
    var m = slot("", 3, cells[3]);
    m.className = "slot";
    frame.appendChild(m);
    frame.appendChild(slot("s2", 4, cells[4]));
    pre.textContent = r[2];
    out.textContent = r[2] + " " + cells.filter(Boolean).join(" ") + ".";
    tr.textContent = T.trans[w] || "";
    mean.innerHTML = '<span class="de" style="color:' + COLOR[k] + '">' + w + "</span> = " + esc(T.mean[w] || "");
    note.innerHTML = T.notes[k];
    [].forEach.call(chips.children, function (b) {
      var on = b.dataset.w === w;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.style.background = on ? COLOR[b.dataset.k] : "";
    });
  }

  D.forEach(function (r) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = r[0];
    b.dataset.w = r[0];
    b.dataset.k = r[1];
    b.setAttribute("aria-pressed", "false");
    b.title = T.mean[r[0]] || "";
    b.addEventListener("click", function () { show(r); });
    chips.appendChild(b);
  });
  show(D[3]);

  var quiz = document.getElementById("quiz");
  T.quiz.forEach(function (q) {
    var box = document.createElement("div");
    box.className = "q";
    box.innerHTML = '<h3><span class="de">' + q[0] + '</span> <span class="mean">' + esc(T.mean[q[0]] || "") + "</span></h3><p>" + q[1] +
      '</p><div class="opts"></div><p class="fb muted"></p>';
    var opts = box.querySelector(".opts"), fb = box.querySelector(".fb");
    fb.textContent = T.pick;
    T.opts.forEach(function (o) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = o[1];
      b.addEventListener("click", function () {
        [].forEach.call(opts.children, function (x) { x.classList.remove("wrong"); });
        if (o[0] === q[2]) {
          b.classList.add("right");
          fb.className = "fb";
          fb.innerHTML = q[3];
        } else {
          b.classList.add("wrong");
          fb.className = "fb muted";
          fb.textContent = T.wrong;
        }
      });
      opts.appendChild(b);
    });
    quiz.appendChild(box);
  });

  var gloss = document.getElementById("gloss");
  if (gloss) {
    GLOSS.forEach(function (g) {
      var box = document.createElement("div");
      box.className = "card gloss";
      var h = document.createElement("h3");
      h.className = { K: "c0", A: "c1", S: "c2" }[g[0]];
      h.textContent = T.glossTitles[g[0]];
      box.appendChild(h);
      var dl = document.createElement("dl");
      g[1].forEach(function (w) {
        var dt = document.createElement("dt");
        dt.className = "de";
        dt.textContent = w;
        var dd = document.createElement("dd");
        dd.textContent = T.mean[w] || "";
        dl.appendChild(dt);
        dl.appendChild(dd);
      });
      box.appendChild(dl);
      gloss.appendChild(box);
    });
  }
})();
