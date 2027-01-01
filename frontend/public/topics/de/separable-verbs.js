/* Interactive parts of the "separable verbs" topic, shared by the fa and en
 * pages. German data lives here once; each page sets window.TOPIC with:
 *   prefixes {p: {pic, core}}      the picture and core idea of each prefix
 *   families {herhin, more, dual, word}  labels of the grouped list filters
 *   bases {base: meaning}          the plain verbs used in the lab
 *   layers {1, 2, 3}               how far the meaning can be guessed
 *   vmean {id}, vwhy {id}, vtr {id}  meaning, why, translation of each verb
 *   drillWhy [], drillTr [], quizWhy [], quizTr [], ui {…small labels}
 *
 * Example markup: |x| renders x as the separable prefix (purple).
 */
(function () {
  var T = window.TOPIC;
  function esc(x) { var d = document.createElement("span"); d.textContent = x; return d.innerHTML; }
  function mark(s) { return esc(s).replace(/\|([^|]+)\|/g, '<b class="ppP">$1</b>'); }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function shuffle(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
  function dots(l) { var n = 4 - l; return '<span class="lvl" aria-hidden="true">' + "●●●".slice(0, n) + "○○○".slice(0, 3 - n) + "</span>"; }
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

  var PREFIXES = ["an", "aus", "auf", "zu", "ein", "ab", "mit", "vor", "nach", "zurück", "weg", "los", "um", "fern"];
  var HERHIN = ["her", "hin", "raus", "rein", "rauf", "runter", "rüber", "herum"];
  var MORE = ["zusammen", "weiter", "vorbei", "bei", "fest", "hoch", "fort", "da", "dar", "entgegen"];
  // The full forms share the picture of the short ones.
  var LONG = {
    heraus: "raus", hinaus: "raus", herein: "rein", hinein: "rein", herauf: "rauf", hinauf: "rauf",
    herunter: "runter", hinunter: "runter", "herüber": "rüber", "hinüber": "rüber"
  };
  // List filter: the fourteen get a button each, the rest one per family.
  var FAMILIES = [
    ["herhin", HERHIN.concat(["heraus", "herunter"])],
    ["more", MORE],
    ["dual", ["durch", "über", "unter", "wieder", "wider", "voll"]],
    ["word", ["teil", "statt", "heim", "frei", "kennen", "leid", "fertig", "kaputt", "krank"]]
  ];

  /* Small pictures: the dark dot is the thing that moves, the purple arrow is
   * the prefix, grey is the place. Cards show the same pictures on their back:
   * after a change run frontend/scripts/export_separable_verbs.mjs. */
  var picCount = 0;
  function pic(p) {
    p = LONG[p] || p;
    var id = "m" + (++picCount);
    var A = 'style="fill:none;stroke:var(--sep);stroke-width:2.5" marker-end="url(#' + id + ')"';
    var G = 'style="fill:none;stroke:var(--muted);stroke-width:2"';
    var D = function (x, y) { return '<circle cx="' + x + '" cy="' + y + '" r="6" style="fill:var(--ink)"/>'; };
    var ME = function (x) { return '<circle cx="' + x + '" cy="24" r="7" ' + G + '/><path d="M' + (x - 10) + " 52Q" + x + " 26 " + (x + 10) + ' 52" ' + G + "/>"; };
    var STAIRS = '<path d="M14 58H40V44H66V30H92V16H112" ' + G + "/>";
    var P = 'style="fill:none;stroke:var(--sep);stroke-width:3;stroke-linecap:round;stroke-linejoin:round"';
    var s = {
      durch: '<path d="M60 4V22M60 42V60" style="fill:none;stroke:var(--muted);stroke-width:7"/>' + D(16, 32) + '<path d="M28 32H106" ' + A + "/>",
      "über": '<rect x="46" y="30" width="28" height="28" rx="3" style="fill:var(--muted)"/>' + D(14, 50) + '<path d="M20 40Q60 -22 102 48" ' + A + "/>",
      unter: '<path d="M12 28H108" ' + G + "/>" + D(60, 12) + '<path d="M60 22V56" ' + A + "/>",
      wieder: '<path d="M8 54H112" ' + G + "/>" + D(14, 44) + '<path d="M20 34Q38 0 56 42" ' + A + '/><path d="M64 34Q82 0 100 42" ' + A + "/>",
      wider: '<rect x="98" y="6" width="7" height="52" rx="2" style="fill:var(--muted)"/>' + D(16, 18) + '<path d="M28 18L92 32" ' + G + '/><path d="M92 32L26 48" ' + A + "/>",
      voll: '<path d="M42 14H78L74 56H46Z" style="fill:color-mix(in srgb, var(--sep) 45%, transparent)"/><path d="M40 8L46 56H74L80 8" ' + G + '/><path d="M42 14H78" ' + P + "/>",
      teil: '<circle cx="60" cy="32" r="24" ' + G + '/><path d="M60 32V8A24 24 0 0 1 84 32Z" style="fill:var(--sep)"/>',
      statt: '<path d="M20 56H100" ' + G + '/><path d="M60 54C50 40 44 33 44 23A16 16 0 0 1 76 23C76 33 70 40 60 54Z" ' + P + "/>" + D(60, 23),
      heim: '<path d="M70 58V30L91 12L112 30V58Z" ' + G + '/><path d="M91 50C82 43 80 40 80 36A5.5 5.5 0 0 1 91 34A5.5 5.5 0 0 1 102 36C102 40 100 43 91 50Z" style="fill:var(--sep)"/>' + D(14, 44) + '<path d="M26 44H64" ' + A + "/>",
      frei: '<g style="fill:var(--muted);opacity:.55"><rect x="22" y="10" width="20" height="18" rx="3"/><rect x="50" y="10" width="20" height="18" rx="3"/><rect x="78" y="10" width="20" height="18" rx="3"/><rect x="22" y="36" width="20" height="18" rx="3"/><rect x="78" y="36" width="20" height="18" rx="3"/></g><rect x="50" y="36" width="20" height="18" rx="3" ' + P + "/>",
      kennen: ME(24) + ME(96) + '<path d="M60 36H42" ' + A + '/><path d="M60 36H78" ' + A + "/>",
      leid: '<circle cx="60" cy="32" r="24" ' + G + '/><circle cx="51" cy="26" r="2.5" style="fill:var(--ink)"/><circle cx="69" cy="26" r="2.5" style="fill:var(--ink)"/><path d="M49 45Q60 34 71 45" ' + P + "/>",
      fertig: '<rect x="38" y="10" width="44" height="44" rx="6" ' + G + '/><path d="M48 33L57 42L78 16" ' + P + "/>",
      kaputt: '<rect x="34" y="10" width="52" height="44" rx="6" ' + G + '/><path d="M62 10L53 24L67 33L56 43L61 54" ' + P + "/>",
      krank: '<rect x="38" y="4" width="44" height="56" rx="4" ' + G + '/><path d="M60 13V31M51 22H69" ' + P + '/><path d="M47 42H73M47 50H65" ' + G + "/>",
      her: D(14, 32) + '<path d="M26 32H84" ' + A + "/>" + ME(102),
      hin: ME(18) + D(40, 32) + '<path d="M52 32H108" ' + A + "/>",
      raus: '<path d="M8 58V28L30 10L52 28V58Z" ' + G + "/>" + D(30, 42) + '<path d="M40 42H108" ' + A + "/>",
      rein: '<path d="M68 58V28L90 10L112 28V58Z" ' + G + '/><path d="M10 42H78" ' + A + "/>" + D(92, 42),
      rauf: STAIRS + D(24, 48) + '<path d="M32 36L76 10" ' + A + "/>",
      runter: STAIRS + D(102, 7) + '<path d="M88 12L30 38" ' + A + "/>",
      "rüber": '<path d="M44 8V56M76 8V56" style="stroke:var(--muted);stroke-width:2;stroke-dasharray:6 5"/>' + D(20, 32) + '<path d="M32 32H104" ' + A + "/>",
      herum: D(12, 44) + '<path d="M22 40Q36 2 50 32T78 32T106 18" ' + A + "/>",
      zusammen: D(12, 32) + D(108, 32) + '<path d="M22 32H52" ' + A + '/><path d="M98 32H68" ' + A + "/>",
      weiter: D(14, 32) + '<path d="M24 32H56" ' + G + '/><path d="M60 24V40" ' + G + '/><path d="M66 32H108" ' + A + "/>",
      vorbei: '<rect x="46" y="32" width="28" height="24" rx="3" style="fill:var(--muted)"/>' + D(12, 18) + '<path d="M22 18H108" ' + A + "/>",
      bei: '<rect x="74" y="14" width="36" height="36" rx="5" ' + G + '/><path d="M12 32H50" ' + A + "/>" + D(62, 32),
      fest: '<rect x="56" y="4" width="8" height="56" rx="2" style="fill:var(--muted)"/>' + D(60, 32) + '<circle cx="60" cy="32" r="13" style="fill:none;stroke:var(--sep);stroke-width:4"/>',
      hoch: '<path d="M36 60H84" ' + G + "/>" + D(60, 50) + '<path d="M60 40V8" ' + A + "/>",
      fort: '<path d="M8 50H112" ' + G + "/>" + D(16, 36) + '<path d="M26 36L106 14" ' + A + "/>",
      da: '<path d="M20 52H100" ' + G + "/>" + D(60, 44) + '<path d="M60 6V34" ' + A + "/>",
      dar: ME(18) + '<rect x="70" y="12" width="40" height="40" rx="4" ' + G + "/>" + D(90, 32) + '<path d="M36 32H66" ' + A + "/>",
      entgegen: D(14, 32) + '<path d="M24 32H56" ' + A + '/><path d="M88 32H66" ' + G + "/>" + ME(104),
      an: '<rect x="96" y="8" width="7" height="48" rx="2" style="fill:var(--muted)"/><path d="M12 32H76" ' + A + '/>' + D(88, 32),
      aus: '<rect x="8" y="14" width="44" height="36" rx="5" ' + G + '/>' + D(30, 32) + '<path d="M40 32H108" ' + A + '/>',
      auf: '<path d="M16 56H104" ' + G + '/>' + D(60, 48) + '<path d="M60 40V10" ' + A + '/>',
      zu: '<rect x="34" y="26" width="52" height="30" rx="3" ' + G + '/><path d="M34 26H86" style="stroke:var(--sep);stroke-width:4"/><path d="M30 10Q62 -2 84 16" ' + A + '/>',
      ein: '<rect x="68" y="14" width="44" height="36" rx="5" ' + G + '/><path d="M10 32H78" ' + A + '/>' + D(92, 32),
      ab: '<rect x="12" y="20" width="54" height="6" rx="2" style="fill:var(--muted)"/>' + D(38, 13) + '<path d="M58 20Q88 24 102 50" ' + A + '/>',
      mit: D(18, 22) + D(18, 44) + '<path d="M28 22H100" ' + A + '/><path d="M28 44H100" ' + A + '/>',
      vor: D(24, 32) + '<path d="M34 32H56" ' + A + '/><rect x="64" y="16" width="40" height="32" rx="5" style="fill:color-mix(in srgb, var(--sep) 14%, var(--surface));stroke:var(--sep);stroke-width:1.5;stroke-dasharray:4 3"/>',
      nach: '<circle cx="34" cy="32" r="6" style="fill:var(--sep)"/><path d="M44 32H76" ' + A + '/>' + D(96, 32),
      "zurück": D(18, 20) + '<path d="M28 20H82Q102 20 102 35Q102 50 82 50H30" ' + A + '/>',
      weg: D(16, 32) + '<path d="M26 32H108" style="fill:none;stroke:var(--sep);stroke-width:2.5;stroke-dasharray:6 5" marker-end="url(#' + id + ')"/>',
      los: '<path d="M18 10V54" ' + G + '/>' + D(30, 32) + '<path d="M42 32H104" ' + A + '/><path d="M44 22H70M44 42H70" style="stroke:var(--sep);stroke-width:1.5;opacity:.5"/>',
      um: '<path d="M60 12A20 20 0 1 1 40 32" ' + A + '/>' + D(60, 32),
      fern: '<circle cx="16" cy="32" r="7" ' + G + '/><circle cx="16" cy="32" r="2.5" style="fill:var(--ink)"/><path d="M28 32H96" style="fill:none;stroke:var(--sep);stroke-width:2;stroke-dasharray:3 4" marker-end="url(#' + id + ')"/><rect x="102" y="28" width="9" height="9" rx="2" style="fill:var(--muted)"/>'
    }[p];
    if (!s) return "";
    return '<svg viewBox="0 0 120 64" aria-hidden="true"><defs><marker id="' + id + '" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" style="fill:var(--sep)"/></marker></defs>' + s + "</svg>";
  }

  // [id, verb as shown, prefix, base verb, layer 1-3, example]
  var VERBS = [
    ["anmachen", "anmachen", "an", "machen", 2, "Es ist dunkel. Mach bitte das Licht |an|."],
    ["ankommen", "ankommen", "an", "kommen", 1, "Der Zug kommt um acht |an|."],
    ["anrufen", "anrufen", "an", "rufen", 2, "Ich rufe dich morgen |an|."],
    ["anziehen", "anziehen", "an", "ziehen", 1, "Zieh dir eine Jacke |an|!"],
    ["anfangen", "anfangen", "an", "fangen", 2, "Der Film fängt um acht |an|."],
    ["ansehen", "ansehen", "an", "sehen", 1, "Sieh mal das Foto |an|!"],
    ["annehmen", "annehmen", "an", "nehmen", 2, "Ich nehme das Angebot |an|."],
    ["ankreuzen", "ankreuzen", "an", "kreuzen", 1, "Kreuzen Sie bitte die richtige Antwort |an|."],
    ["ausmachen", "ausmachen", "aus", "machen", 2, "Mach bitte den Fernseher |aus|."],
    ["aussteigen", "aussteigen", "aus", "steigen", 1, "Wir steigen am Bahnhof |aus|."],
    ["ausgehen", "ausgehen", "aus", "gehen", 1, "Gehen wir heute Abend |aus|?"],
    ["ausziehen", "ausziehen", "aus", "ziehen", 1, "Zieh bitte die Schuhe |aus|."],
    ["austrinken", "austrinken", "aus", "trinken", 2, "Trink deinen Tee |aus|, er wird kalt."],
    ["ausfuellen", "ausfüllen", "aus", "füllen", 2, "Bitte füllen Sie das Formular |aus|."],
    ["ausschlafen", "ausschlafen", "aus", "schlafen", 2, "Am Sonntag schlafe ich |aus|."],
    ["ausgeben", "ausgeben", "aus", "geben", 2, "Ich gebe zu viel Geld für Kleidung |aus|."],
    ["aussehen", "aussehen", "aus", "sehen", 3, "Du siehst müde |aus|."],
    ["aufstehen", "aufstehen", "auf", "stehen", 1, "Ich stehe jeden Tag um sieben |auf|."],
    ["aufmachen", "aufmachen", "auf", "machen", 2, "Mach bitte das Fenster |auf|."],
    ["aufwachen", "aufwachen", "auf", "wachen", 2, "Ich wache oft um fünf |auf|."],
    ["aufraeumen", "aufräumen", "auf", "räumen", 2, "Heute räume ich mein Zimmer |auf|."],
    ["aufessen", "aufessen", "auf", "essen", 2, "Iss bitte deinen Teller |auf|!"],
    ["auffuellen", "auffüllen", "auf", "füllen", 2, "Füll bitte mein Glas |auf|."],
    ["aufschreiben", "aufschreiben", "auf", "schreiben", 2, "Schreib dir die Nummer |auf|."],
    ["aufhoeren", "aufhören", "auf", "hören", 3, "Hör |auf|, mich zu stören!"],
    ["aufpassen", "aufpassen", "auf", "passen", 3, "Pass |auf|, da kommt ein Auto!"],
    ["zumachen", "zumachen", "zu", "machen", 2, "Mach die Tür |zu|, es ist kalt."],
    ["zuhoeren", "zuhören", "zu", "hören", 1, "Hör mir bitte |zu|."],
    ["zuschauen", "zuschauen", "zu", "schauen", 1, "Ich schaue den Kindern beim Spielen |zu|."],
    ["zunehmen", "zunehmen", "zu", "nehmen", 2, "Im Winter nehme ich immer |zu|."],
    ["zugeben", "zugeben", "zu", "geben", 3, "Gib es |zu|: Du hast den Kuchen gegessen!"],
    ["einsteigen", "einsteigen", "ein", "steigen", 1, "Steig schnell |ein|, der Bus fährt gleich!"],
    ["einkaufen", "einkaufen", "ein", "kaufen", 2, "Ich kaufe nach der Arbeit |ein|."],
    ["einladen", "einladen", "ein", "laden", 1, "Ich lade dich zum Essen |ein|."],
    ["einschlafen", "einschlafen", "ein", "schlafen", 2, "Ich schlafe oft vor dem Fernseher |ein|."],
    ["einpacken", "einpacken", "ein", "packen", 1, "Pack einen warmen Pulli |ein|!"],
    ["einfuellen", "einfüllen", "ein", "füllen", 1, "Ich fülle das Wasser in die Flasche |ein|."],
    ["einziehen", "einziehen", "ein", "ziehen", 1, "Wir ziehen nächsten Monat in die neue Wohnung |ein|."],
    ["abfahren", "abfahren", "ab", "fahren", 1, "Der Zug fährt um neun |ab|."],
    ["abholen", "abholen", "ab", "holen", 1, "Ich hole dich am Bahnhof |ab|."],
    ["abnehmen", "abnehmen", "ab", "nehmen", 2, "Ich habe drei Kilo |ab|genommen."],
    ["absagen", "absagen", "ab", "sagen", 2, "Ich muss den Termin leider |ab|sagen."],
    ["abschreiben", "abschreiben", "ab", "schreiben", 2, "Er hat die Hausaufgaben von mir |ab|geschrieben."],
    ["abwaschen", "abwaschen", "ab", "waschen", 2, "Wer wäscht heute |ab|?"],
    ["abgeben", "abgeben", "ab", "geben", 1, "Gebt bitte die Tests |ab|."],
    ["mitkommen", "mitkommen", "mit", "kommen", 1, "Wir gehen ins Kino. Kommst du |mit|?"],
    ["mitbringen", "mitbringen", "mit", "bringen", 1, "Bring bitte Brot |mit|."],
    ["mitnehmen", "mitnehmen", "mit", "nehmen", 1, "Nimm einen Schirm |mit|, es regnet."],
    ["mitmachen", "mitmachen", "mit", "machen", 2, "Wir spielen Fußball. Machst du |mit|?"],
    ["vorstellen", "sich vorstellen", "vor", "stellen", 2, "Darf ich mich |vor|stellen? Ich heiße Sara."],
    ["vorstellen-bild", "sich etwas vorstellen", "vor", "stellen", 2, "Stell dir |vor|, wir fliegen nach Japan!"],
    ["vorbereiten", "vorbereiten", "vor", "bereiten", 2, "Ich bereite das Essen schon |vor|."],
    ["vorlesen", "vorlesen", "vor", "lesen", 1, "Ich lese den Kindern eine Geschichte |vor|."],
    ["vorschlagen", "vorschlagen", "vor", "schlagen", 2, "Ich schlage |vor|, wir gehen spazieren."],
    ["vorhaben", "vorhaben", "vor", "haben", 2, "Was hast du am Wochenende |vor|?"],
    ["nachmachen", "nachmachen", "nach", "machen", 2, "Das Kind macht alles |nach|."],
    ["nachdenken", "nachdenken", "nach", "denken", 2, "Ich denke noch darüber |nach|."],
    ["nachsehen", "nachsehen", "nach", "sehen", 2, "Ich sehe mal im Kalender |nach|."],
    ["nachfragen", "nachfragen", "nach", "fragen", 2, "Ich frage beim Arzt noch einmal |nach|."],
    ["zurueckkommen", "zurückkommen", "zurück", "kommen", 1, "Wann kommst du |zurück|?"],
    ["zurueckgeben", "zurückgeben", "zurück", "geben", 1, "Gib mir bitte mein Buch |zurück|."],
    ["zurueckrufen", "zurückrufen", "zurück", "rufen", 1, "Ich rufe dich gleich |zurück|."],
    ["weggehen", "weggehen", "weg", "gehen", 1, "Geh nicht |weg|, ich bin gleich da."],
    ["wegwerfen", "wegwerfen", "weg", "werfen", 1, "Wirf das nicht |weg|!"],
    ["wegnehmen", "wegnehmen", "weg", "nehmen", 1, "Nimm ihm das Messer |weg|!"],
    ["losfahren", "losfahren", "los", "fahren", 1, "Wann fahren wir |los|?"],
    ["losgehen", "losgehen", "los", "gehen", 2, "Gleich geht der Film |los|."],
    ["umsteigen", "umsteigen", "um", "steigen", 2, "In Köln müssen wir |um|steigen."],
    ["umziehen", "umziehen", "um", "ziehen", 2, "Wir ziehen nach Berlin |um|."],
    ["umdrehen", "sich umdrehen", "um", "drehen", 1, "Dreh dich mal |um|!"],
    ["fernsehen", "fernsehen", "fern", "sehen", 2, "Abends sehen wir oft |fern|."],
    ["herkommen", "herkommen", "her", "kommen", 1, "Komm mal bitte |her|!"],
    ["herstellen", "herstellen", "her", "stellen", 2, "Die Firma stellt Möbel |her|."],
    ["hingehen", "hingehen", "hin", "gehen", 1, "Da gehe ich nicht |hin|."],
    ["hinsetzen", "sich hinsetzen", "hin", "setzen", 1, "Setz dich bitte |hin|!"],
    ["hinfallen", "hinfallen", "hin", "fallen", 2, "Das Kind ist |hin|gefallen."],
    ["rausgehen", "rausgehen", "raus", "gehen", 1, "Gehen wir kurz |raus|?"],
    ["herausfinden", "herausfinden", "heraus", "finden", 2, "Ich finde es |heraus|."],
    ["reinkommen", "reinkommen", "rein", "kommen", 1, "Komm |rein|, die Tür ist offen!"],
    ["raufgehen", "raufgehen", "rauf", "gehen", 1, "Geh schon mal |rauf|, ich komme gleich."],
    ["runterfallen", "runterfallen", "runter", "fallen", 1, "Das Glas ist |runter|gefallen."],
    ["herunterladen", "herunterladen", "herunter", "laden", 1, "Ich lade die App |herunter|."],
    ["rueberkommen", "rüberkommen", "rüber", "kommen", 1, "Kommst du kurz zu uns |rüber|?"],
    ["herumlaufen", "herumlaufen", "herum", "laufen", 2, "Die Kinder laufen im Garten |herum|."],
    ["zusammenarbeiten", "zusammenarbeiten", "zusammen", "arbeiten", 1, "Wir arbeiten gut |zusammen|."],
    ["zusammenfassen", "zusammenfassen", "zusammen", "fassen", 2, "Fass den Text bitte kurz |zusammen|."],
    ["weitermachen", "weitermachen", "weiter", "machen", 1, "Mach |weiter|, das ist gut!"],
    ["weiterfahren", "weiterfahren", "weiter", "fahren", 1, "Der Bus fährt gleich |weiter|."],
    ["vorbeikommen", "vorbeikommen", "vorbei", "kommen", 2, "Komm doch heute Abend |vorbei|!"],
    ["vorbeigehen", "vorbeigehen", "vorbei", "gehen", 2, "Keine Angst, das geht |vorbei|."],
    ["beibringen", "beibringen", "bei", "bringen", 3, "Meine Oma hat mir das Kochen |bei|gebracht."],
    ["beitragen", "beitragen", "bei", "tragen", 2, "Jeder kann etwas |bei|tragen."],
    ["festhalten", "sich festhalten", "fest", "halten", 1, "Halt dich |fest|!"],
    ["feststellen", "feststellen", "fest", "stellen", 2, "Ich stelle |fest|, dass etwas fehlt."],
    ["hochheben", "hochheben", "hoch", "heben", 1, "Kannst du das Kind |hoch|heben?"],
    ["hochladen", "hochladen", "hoch", "laden", 1, "Ich lade das Foto |hoch|."],
    ["fortsetzen", "fortsetzen", "fort", "setzen", 2, "Wir setzen das Gespräch morgen |fort|."],
    ["dableiben", "dableiben", "da", "bleiben", 1, "Bleib noch ein bisschen |da|!"],
    ["darstellen", "darstellen", "dar", "stellen", 2, "Das Bild stellt eine Stadt |dar|."],
    ["entgegenkommen", "entgegenkommen", "entgegen", "kommen", 1, "Sie kommt mir auf der Straße |entgegen|."],
    ["durchlesen", "durchlesen", "durch", "lesen", 2, "Lies den Text bitte |durch|."],
    ["durchfallen", "durchfallen", "durch", "fallen", 2, "Er ist bei der Prüfung |durch|gefallen."],
    ["ueberkochen", "überkochen", "über", "kochen", 1, "Schnell, die Milch kocht |über|!"],
    ["untergehen", "untergehen", "unter", "gehen", 1, "Die Sonne geht um acht |unter|."],
    ["unterbringen", "unterbringen", "unter", "bringen", 2, "Wir bringen euch bei Freunden |unter|."],
    ["wiedersehen", "wiedersehen", "wieder", "sehen", 1, "Wann sehen wir uns |wieder|?"],
    ["widerspiegeln", "widerspiegeln", "wider", "spiegeln", 2, "Der See spiegelt den Himmel |wider|."],
    ["volltanken", "volltanken", "voll", "tanken", 1, "Ich muss noch |voll|tanken."],
    ["teilnehmen", "teilnehmen", "teil", "nehmen", 1, "Ich nehme an einem Kurs |teil|."],
    ["stattfinden", "stattfinden", "statt", "finden", 3, "Das Konzert findet im Park |statt|."],
    ["heimgehen", "heimgehen", "heim", "gehen", 1, "Ich gehe jetzt |heim|."],
    ["freihaben", "freihaben", "frei", "haben", 1, "Morgen habe ich |frei|."],
    ["kennenlernen", "kennenlernen", "kennen", "lernen", 2, "Wir haben uns in Wien |kennen|gelernt."],
    ["leidtun", "leidtun", "leid", "tun", 2, "Das tut mir |leid|."],
    ["fertigmachen", "fertigmachen", "fertig", "machen", 1, "Ich mache das schnell |fertig|."],
    ["kaputtmachen", "kaputtmachen", "kaputt", "machen", 1, "Mach das nicht |kaputt|!"],
    ["krankschreiben", "krankschreiben", "krank", "schreiben", 2, "Der Arzt hat mich |krank|geschrieben."],
    ["anbieten", "anbieten", "an", "bieten", 2, "Darf ich Ihnen einen Tee |an|bieten?"],
    ["anmelden", "sich anmelden", "an", "melden", 2, "Ich melde mich für den Kurs |an|."],
    ["anschauen", "anschauen", "an", "schauen", 1, "Schau dir das Bild |an|!"],
    ["anhoeren", "anhören", "an", "hören", 1, "Hör dir das Lied |an|!"],
    ["anhalten", "anhalten", "an", "halten", 2, "Der Bus hält hier nicht |an|."],
    ["anprobieren", "anprobieren", "an", "probieren", 1, "Kann ich die Hose |an|probieren?"],
    ["ansprechen", "ansprechen", "an", "sprechen", 2, "Er hat mich auf der Straße |an|gesprochen."],
    ["anklicken", "anklicken", "an", "klicken", 1, "Klick den Link |an|!"],
    ["einschalten", "einschalten", "ein", "schalten", 2, "Schalte bitte das Radio |ein|."],
    ["ausschalten", "ausschalten", "aus", "schalten", 2, "Schalte dein Handy |aus|!"],
    ["ausprobieren", "ausprobieren", "aus", "probieren", 2, "Ich probiere ein neues Rezept |aus|."],
    ["ausdrucken", "ausdrucken", "aus", "drucken", 1, "Druck bitte das Ticket |aus|."],
    ["auspacken", "auspacken", "aus", "packen", 1, "Pack das Geschenk |aus|!"],
    ["aussuchen", "aussuchen", "aus", "suchen", 2, "Such dir ein Eis |aus|!"],
    ["ausruhen", "sich ausruhen", "aus", "ruhen", 2, "Ich muss mich kurz |aus|ruhen."],
    ["aussprechen", "aussprechen", "aus", "sprechen", 1, "Wie spricht man das Wort |aus|?"],
    ["ausfallen", "ausfallen", "aus", "fallen", 2, "Der Unterricht fällt heute |aus|."],
    ["ausrechnen", "ausrechnen", "aus", "rechnen", 2, "Rechne bitte den Preis |aus|."],
    ["aufgeben", "aufgeben", "auf", "geben", 3, "Gib nicht |auf|!"],
    ["aufheben", "aufheben", "auf", "heben", 1, "Heb bitte das Papier |auf|."],
    ["aufladen", "aufladen", "auf", "laden", 2, "Ich muss mein Handy |auf|laden."],
    ["aufbauen", "aufbauen", "auf", "bauen", 1, "Wir bauen das Zelt |auf|."],
    ["aufhaengen", "aufhängen", "auf", "hängen", 1, "Häng bitte deine Jacke |auf|."],
    ["aufnehmen", "aufnehmen", "auf", "nehmen", 2, "Ich nehme das Gespräch |auf|."],
    ["auflegen", "auflegen", "auf", "legen", 2, "Sie hat einfach |auf|gelegt."],
    ["aufschliessen", "aufschließen", "auf", "schließen", 2, "Schließ bitte die Tür |auf|."],
    ["auffallen", "auffallen", "auf", "fallen", 3, "Der Fehler ist mir nicht |auf|gefallen."],
    ["abschliessen", "abschließen", "ab", "schließen", 2, "Schließ bitte die Tür |ab|!"],
    ["abfliegen", "abfliegen", "ab", "fliegen", 1, "Das Flugzeug fliegt um zehn |ab|."],
    ["ablehnen", "ablehnen", "ab", "lehnen", 2, "Er lehnt das Angebot |ab|."],
    ["abbrechen", "abbrechen", "ab", "brechen", 2, "Sie bricht das Studium |ab|."],
    ["abtrocknen", "abtrocknen", "ab", "trocknen", 1, "Trockne bitte das Geschirr |ab|."],
    ["abheben", "abheben", "ab", "heben", 2, "Ich hebe hundert Euro |ab|."],
    ["abstellen", "abstellen", "ab", "stellen", 2, "Stell das Fahrrad hier |ab|."],
    ["abhaengen", "abhängen", "ab", "hängen", 2, "Das hängt vom Wetter |ab|."],
    ["abreisen", "abreisen", "ab", "reisen", 1, "Wir reisen morgen |ab|."],
    ["eingeben", "eingeben", "ein", "geben", 1, "Geben Sie bitte Ihr Passwort |ein|."],
    ["einzahlen", "einzahlen", "ein", "zahlen", 1, "Ich zahle Geld auf mein Konto |ein|."],
    ["einstellen", "einstellen", "ein", "stellen", 2, "Die Firma stellt neue Leute |ein|."],
    ["einrichten", "einrichten", "ein", "richten", 2, "Wir richten die Wohnung |ein|."],
    ["einfallen", "einfallen", "ein", "fallen", 2, "Sein Name fällt mir nicht |ein|."],
    ["mitteilen", "mitteilen", "mit", "teilen", 2, "Teilen Sie mir bitte Ihre Adresse |mit|."],
    ["mitspielen", "mitspielen", "mit", "spielen", 1, "Darf ich |mit|spielen?"],
    ["vorkommen", "vorkommen", "vor", "kommen", 2, "Das kommt |vor|."],
    ["vorziehen", "vorziehen", "vor", "ziehen", 2, "Ich ziehe Tee |vor|."],
    ["nachholen", "nachholen", "nach", "holen", 2, "Ich hole die Prüfung im Mai |nach|."],
    ["nachschlagen", "nachschlagen", "nach", "schlagen", 2, "Ich schlage das Wort im Wörterbuch |nach|."],
    ["zurueckgehen", "zurückgehen", "zurück", "gehen", 1, "Geh bitte |zurück|!"],
    ["zurueckzahlen", "zurückzahlen", "zurück", "zahlen", 1, "Ich zahle dir das Geld morgen |zurück|."],
    ["weglaufen", "weglaufen", "weg", "laufen", 1, "Der Hund ist |weg|gelaufen."],
    ["wegfahren", "wegfahren", "weg", "fahren", 1, "Am Wochenende fahren wir |weg|."],
    ["loslassen", "loslassen", "los", "lassen", 1, "Lass mich |los|!"],
    ["umtauschen", "umtauschen", "um", "tauschen", 2, "Ich möchte das Hemd |um|tauschen."],
    ["umsehen", "sich umsehen", "um", "sehen", 1, "Ich sehe mich nur |um|."],
    ["umfallen", "umfallen", "um", "fallen", 1, "Die Vase ist |um|gefallen."],
    ["zusammenpassen", "zusammenpassen", "zusammen", "passen", 1, "Die Farben passen gut |zusammen|."],
    ["zulassen", "zulassen", "zu", "lassen", 2, "Das lasse ich nicht |zu|."],
    ["zusagen", "zusagen", "zu", "sagen", 2, "Sie hat für Samstag |zu|gesagt."],
    ["weitergehen", "weitergehen", "weiter", "gehen", 1, "Gehen wir |weiter|!"],
    ["hinlegen", "sich hinlegen", "hin", "legen", 1, "Leg dich ein bisschen |hin|!"],
    ["rausbringen", "rausbringen", "raus", "bringen", 1, "Bring bitte den Müll |raus|!"],
    ["festlegen", "festlegen", "fest", "legen", 2, "Wir legen heute den Termin |fest|."],
    ["durchfuehren", "durchführen", "durch", "führen", 2, "Wir führen das Projekt gemeinsam |durch|."]
  ];

  // The printable sheet (scripts/sheets/) only needs the data.
  if (window.TOPIC_SHEET) { window.TOPIC_SHEET({ verbs: VERBS, pic: pic }); return; }
  // What the verb does, before and after: the light is out -> it is on.
  var SCENES = {
    "anmachen": ["🌑", "💡"],
    "ankommen": ["🚆", "📍"],
    "anrufen": ["📱", "🙋"],
    "anziehen": ["🧥", "🧍"],
    "anfangen": ["🎬", "▶️"],
    "ansehen": ["👀", "🖼️"],
    "annehmen": ["🎁", "🤝"],
    "ankreuzen": ["⬜", "❎"],
    "ausmachen": ["💡", "🌑"],
    "aussteigen": ["🚌", "🚶"],
    "ausgehen": ["🏠", "🌃"],
    "ausziehen": ["👟", "🦶"],
    "austrinken": ["🥛", "🫙"],
    "ausfuellen": ["📄", "📝"],
    "ausschlafen": ["😴", "🌞"],
    "ausgeben": ["👛", "💸"],
    "aussehen": ["👤", "🪞"],
    "aufstehen": ["🛏️", "🧍"],
    "aufmachen": ["🚪", "🌬️"],
    "aufwachen": ["😴", "👀"],
    "aufraeumen": ["🌪️", "✨"],
    "aufessen": ["🍝", "🍽️"],
    "auffuellen": ["🥃", "🥛"],
    "aufschreiben": ["💭", "📝"],
    "aufhoeren": ["🏃", "✋"],
    "aufpassen": ["🚗", "⚠️"],
    "zumachen": ["🌬️", "🚪"],
    "zuhoeren": ["🗣️", "👂"],
    "zuschauen": ["🤹", "👀"],
    "zunehmen": ["🍰", "⚖️"],
    "zugeben": ["🤥", "😔"],
    "einsteigen": ["🚶", "🚌"],
    "einkaufen": ["🛒", "🏠"],
    "einladen": ["💌", "🏡"],
    "einschlafen": ["🥱", "😴"],
    "einpacken": ["👕", "🧳"],
    "einfuellen": ["💧", "🍶"],
    "einziehen": ["📦", "🏠"],
    "abfahren": ["🚆", "💨"],
    "abholen": ["🚉", "🚗"],
    "abnehmen": ["⚖️", "🪶"],
    "absagen": ["📅", "❌"],
    "abschreiben": ["👀", "✍️"],
    "abwaschen": ["🍝", "🧼"],
    "abgeben": ["📝", "🧑‍🏫"],
    "mitkommen": ["🚶", "👫"],
    "mitbringen": ["🍞", "🏡"],
    "mitnehmen": ["☂️", "🚶"],
    "mitmachen": ["🙋", "👥"],
    "vorstellen": ["🙋", "🤝"],
    "vorstellen-bild": ["🧠", "💭"],
    "vorbereiten": ["🔪", "🍲"],
    "vorlesen": ["📖", "🧒"],
    "vorschlagen": ["💡", "🗣️"],
    "vorhaben": ["💭", "🗓️"],
    "nachmachen": ["🙆", "🙆"],
    "nachdenken": ["❓", "🤔"],
    "nachsehen": ["❓", "🔍"],
    "nachfragen": ["❓", "☎️"],
    "zurueckkommen": ["🌍", "🏠"],
    "zurueckgeben": ["📕", "↩️"],
    "zurueckrufen": ["📵", "📞"],
    "weggehen": ["🚶", "👋"],
    "wegwerfen": ["🍌", "🗑️"],
    "wegnehmen": ["🔪", "🚫"],
    "losfahren": ["🚗", "🛣️"],
    "losgehen": ["⏳", "🎬"],
    "umsteigen": ["🚆", "🚇"],
    "umziehen": ["🏠", "🏡"],
    "umdrehen": ["🧍", "🔄"],
    "fernsehen": ["🛋️", "📺"],
    "herkommen": ["🚶", "🙋"],
    "herstellen": ["🪵", "🪑"],
    "hingehen": ["🚶", "📍"],
    "hinsetzen": ["🧍", "🪑"],
    "hinfallen": ["🏃", "🤕"],
    "rausgehen": ["🏠", "🌳"],
    "herausfinden": ["🔍", "💡"],
    "reinkommen": ["🚪", "🏠"],
    "raufgehen": ["🚶", "🔝"],
    "runterfallen": ["🥛", "💥"],
    "herunterladen": ["☁️", "📲"],
    "rueberkommen": ["🏘️", "🚶"],
    "herumlaufen": ["🏃", "🌀"],
    "zusammenarbeiten": ["👩‍💻", "🤝"],
    "zusammenfassen": ["📚", "📄"],
    "weitermachen": ["⏸️", "▶️"],
    "weiterfahren": ["🚏", "🚌"],
    "vorbeikommen": ["🚶", "☕"],
    "vorbeigehen": ["🌧️", "🌤️"],
    "beibringen": ["👵", "🧑‍🍳"],
    "beitragen": ["🪙", "🫙"],
    "festhalten": ["✋", "✊"],
    "feststellen": ["🔍", "📌"],
    "hochheben": ["🧒", "🙌"],
    "hochladen": ["📷", "☁️"],
    "fortsetzen": ["⏸️", "⏭️"],
    "dableiben": ["👋", "🪑"],
    "darstellen": ["🏙️", "🖼️"],
    "entgegenkommen": ["🚶", "🙋"],
    "durchlesen": ["📖", "✅"],
    "durchfallen": ["📝", "👎"],
    "ueberkochen": ["🥛", "🫧"],
    "untergehen": ["☀️", "🌅"],
    "unterbringen": ["🧳", "🛏️"],
    "wiedersehen": ["👋", "🤗"],
    "widerspiegeln": ["🏔️", "🪞"],
    "volltanken": ["🚗", "⛽"],
    "teilnehmen": ["🙋", "👥"],
    "stattfinden": ["🗓️", "🎶"],
    "heimgehen": ["🌆", "🏠"],
    "freihaben": ["💼", "🏖️"],
    "kennenlernen": ["👤👤", "🤝"],
    "leidtun": ["😬", "🙏"],
    "fertigmachen": ["⏳", "✅"],
    "kaputtmachen": ["📱", "💥"],
    "krankschreiben": ["🤒", "📄"],
    "anbieten": ["🍵", "🤲"],
    "anmelden": ["📝", "✅"],
    "anschauen": ["👀", "🖼️"],
    "anhoeren": ["👂", "🎵"],
    "anhalten": ["🚌", "🛑"],
    "anprobieren": ["👖", "🪞"],
    "ansprechen": ["🗣️", "🙋"],
    "anklicken": ["🖱️", "🔗"],
    "einschalten": ["🔌", "📻"],
    "ausschalten": ["📱", "📴"],
    "ausprobieren": ["🧪", "💡"],
    "ausdrucken": ["🖨️", "📄"],
    "auspacken": ["🎁", "🧸"],
    "aussuchen": ["🍦🍧🍨", "🍦"],
    "ausruhen": ["😮‍💨", "😌"],
    "aussprechen": ["👄", "🔊"],
    "ausfallen": ["📅", "❌"],
    "ausrechnen": ["🔢", "🟰"],
    "aufgeben": ["😣", "🏳️"],
    "aufheben": ["📄⬇️", "🫴"],
    "aufladen": ["🪫", "🔋"],
    "aufbauen": ["🧰", "⛺"],
    "aufhaengen": ["🧥", "🪝"],
    "aufnehmen": ["🎤", "⏺️"],
    "auflegen": ["📞", "🔇"],
    "aufschliessen": ["🔒", "🔓"],
    "auffallen": ["⚪⚪🔴", "👁️"],
    "abschliessen": ["🚪", "🔒"],
    "abfliegen": ["🛫", "☁️"],
    "ablehnen": ["🤝", "🙅"],
    "abbrechen": ["🎓", "💔"],
    "abtrocknen": ["💧", "🍽️"],
    "abheben": ["🏧", "💶"],
    "abstellen": ["🚲", "🅿️"],
    "abhaengen": ["🤔", "🌦️"],
    "abreisen": ["🏨", "🧳"],
    "eingeben": ["⌨️", "🔑"],
    "einzahlen": ["💶", "🏦"],
    "einstellen": ["🧑‍💼", "🏢"],
    "einrichten": ["⬜", "🛋️"],
    "einfallen": ["🤔", "💡"],
    "mitteilen": ["✉️", "👥"],
    "mitspielen": ["🙋", "⚽"],
    "vorkommen": ["🚶", "🤷"],
    "vorziehen": ["☕🍵", "🍵"],
    "nachholen": ["⏰", "📚"],
    "nachschlagen": ["❓", "📖"],
    "zurueckgehen": ["🚶", "↩️"],
    "zurueckzahlen": ["💶", "↩️"],
    "weglaufen": ["🐕", "💨"],
    "wegfahren": ["🚗", "🏞️"],
    "loslassen": ["✊", "🎈"],
    "umtauschen": ["👕", "👔"],
    "umsehen": ["👀", "🔄"],
    "umfallen": ["🏺", "💥"],
    "zusammenpassen": ["🧩", "💞"],
    "zulassen": ["🙋", "👍"],
    "zusagen": ["💌", "🙆"],
    "weitergehen": ["🚶", "➡️"],
    "hinlegen": ["🧍", "🛌"],
    "rausbringen": ["🗑️", "🚛"],
    "festlegen": ["🗓️", "📌"],
    "durchfuehren": ["📋", "🏁"]
  };
  // One picture per plain verb.
  var BASE_PICS = {
    "arbeiten": "💼",
    "bauen": "🧱",
    "bereiten": "🧑‍🍳",
    "bieten": "🤲",
    "bleiben": "📍",
    "brechen": "💔",
    "brennen": "🔥",
    "bringen": "📦",
    "denken": "🧠",
    "drehen": "🔄",
    "drucken": "🖨️",
    "drücken": "👇",
    "essen": "🍽️",
    "fahren": "🚗",
    "fallen": "🍂",
    "fangen": "🧤",
    "fassen": "✊",
    "finden": "🔍",
    "fliegen": "✈️",
    "fragen": "❓",
    "führen": "🧭",
    "füllen": "🫗",
    "geben": "🤲",
    "gehen": "🚶",
    "gucken": "👀",
    "haben": "👜",
    "halten": "✋",
    "hängen": "🪝",
    "heben": "🏋️",
    "holen": "🏃",
    "hören": "👂",
    "kaufen": "🛍️",
    "klappen": "📖",
    "klären": "💬",
    "kleben": "🩹",
    "klicken": "🖱️",
    "kochen": "🍲",
    "kommen": "🙋",
    "kreuzen": "✖️",
    "laden": "📥",
    "lassen": "🫳",
    "laufen": "🏃",
    "legen": "🛌",
    "lehnen": "🧍",
    "leihen": "🤝",
    "leiten": "🧭",
    "lernen": "📚",
    "lesen": "📖",
    "machen": "🛠️",
    "melden": "📣",
    "nehmen": "✋",
    "ordnen": "🗂️",
    "packen": "📦",
    "passen": "🧩",
    "probieren": "🧪",
    "räumen": "🧹",
    "rechnen": "🧮",
    "reisen": "🧳",
    "reißen": "📃",
    "richten": "🎯",
    "rufen": "📢",
    "ruhen": "😌",
    "sagen": "💬",
    "schaffen": "💪",
    "schalten": "🎚️",
    "schauen": "👀",
    "schicken": "📤",
    "schlafen": "😴",
    "schlagen": "👊",
    "schließen": "🔐",
    "schneiden": "✂️",
    "schreiben": "✍️",
    "sehen": "👁️",
    "setzen": "🪑",
    "spiegeln": "🪞",
    "spielen": "⚽",
    "sprechen": "🗣️",
    "springen": "🤸",
    "stecken": "🔌",
    "stehen": "🧍",
    "steigen": "🧗",
    "stellen": "🏺",
    "stimmen": "🗳️",
    "suchen": "🔎",
    "tanken": "⛽",
    "tauschen": "🔁",
    "teilen": "🍕",
    "tragen": "🎒",
    "treffen": "👥",
    "treten": "🦶",
    "trinken": "🥤",
    "trocknen": "🌬️",
    "tun": "🛠️",
    "wachen": "👁️",
    "wählen": "☑️",
    "warten": "⏳",
    "waschen": "🧼",
    "wechseln": "🔁",
    "weisen": "👉",
    "werfen": "🤾",
    "zahlen": "💶",
    "zeigen": "👉",
    "ziehen": "🪢"
  };
  function verbHtml(v) {
    var w = v[1], i = w.indexOf(v[2] + v[3]);
    return '<span class="de">' + esc(w.slice(0, i)) + '<b class="ppP">' + esc(v[2]) + "</b>" + esc(w.slice(i + v[2].length)) + "</span>";
  }
  function why(v) {
    return '<div class="why">' + dots(v[4]) + " " + T.vwhy[v[0]] + "</div>";
  }

  /* ---------- 1. Picture cards ---------- */
  [["pics", PREFIXES], ["picsHer", HERHIN], ["picsMore", MORE]].forEach(function (set) {
    var pics = document.getElementById(set[0]);
    if (!pics) return;
    set[1].forEach(function (p) {
      var c = el("div", "pic");
      c.innerHTML = pic(p) + '<p><b class="ppP de" style="font-size:1.1rem">' + esc(p) + "</b> " + T.prefixes[p].pic + "</p>" +
        '<p class="muted">' + T.prefixes[p].core + "</p>" +
        '<p class="de">' + VERBS.filter(function (v) { return (LONG[v[2]] || v[2]) === p; }).slice(0, 3).map(function (v) { return esc(v[1]); }).join(" · ") + "</p>";
      pics.appendChild(c);
    });
  });

  /* ---------- 2. Lab: prefix + verb ---------- */
  var BASES = ["machen", "ziehen", "steigen", "nehmen", "kommen", "gehen", "geben", "sehen", "füllen"];
  var labBase = document.getElementById("labBase"), labPre = document.getElementById("labPre"), labOut = document.getElementById("labOut");
  var curBase = "machen";
  /* prefix picture + plain verb = the scene before and after */
  function equation(v) {
    var sc = SCENES[v[0]];
    return '<div class="eq"><span class="eqbox">' + pic(v[2]) + '<b class="ppP de">' + esc(v[2]) + "</b></span>" +
      '<span class="eqop">+</span><span class="eqbox eqbase"><span class="scene" aria-hidden="true">' + BASE_PICS[v[3]] + '</span><b class="de">' + esc(v[3]) + "</b><small>" + esc(T.bases[v[3]] || "") + "</small></span>" +
      '<span class="eqop">=</span><span class="eqbox eqres"><span class="scene" aria-hidden="true">' + sc[0] + " <i>→</i> " + sc[1] + "</span>" + verbHtml(v) + "<small>" + esc(T.vmean[v[0]]) + "</small></span></div>";
  }
  function showCombo(v) {
    labOut.innerHTML = equation(v) +
      why(v) + '<p class="ex">' + mark(v[5]) + '</p><p class="muted tr">' + esc(T.vtr[v[0]]) + "</p>";
    [].forEach.call(labPre.children, function (b) { b.setAttribute("aria-pressed", b.dataset.id === v[0] ? "true" : "false"); });
  }
  function drawLab() {
    labPre.textContent = "";
    var first = null;
    VERBS.filter(function (v) { return v[3] === curBase; }).forEach(function (v) {
      var b = el("button", null, null);
      b.type = "button";
      b.dataset.id = v[0];
      b.innerHTML = '<b class="ppP">' + esc(v[2]) + "</b>" + esc(curBase);
      b.addEventListener("click", function () { showCombo(v); });
      labPre.appendChild(b);
      if (!first) first = v;
    });
    showCombo(first);
  }
  if (labBase) {
    seg(labBase, BASES.map(function (b) { return [b, b]; }), function (b) { curBase = b; drawLab(); }, 0);
    drawLab();
  }

  /* ---------- 3. Reference list ---------- */
  var vList = document.getElementById("vlist"), vSearch = document.getElementById("vsearch"), vFilter = document.getElementById("vfilter"), vCount = document.getElementById("vcount");
  var vGroup = "all";
  function drawVerbs() {
    var q = (vSearch.value || "").trim().toLowerCase();
    vList.textContent = "";
    var n = 0;
    VERBS.forEach(function (v) {
      if (vGroup !== "all" && v[2] !== vGroup) {
        var fam = FAMILIES.filter(function (f) { return f[0] === vGroup; })[0];
        if (!fam || fam[1].indexOf(v[2]) < 0) return;
      }
      var m = T.vmean[v[0]] || "";
      if (q && v[1].toLowerCase().indexOf(q) < 0 && m.toLowerCase().indexOf(q) < 0) return;
      n++;
      var d = el("details", null, null);
      d.appendChild(el("summary", null, verbHtml(v) + ' <span class="mean">' + esc(m) + "</span>"));
      d.insertAdjacentHTML("beforeend", equation(v) + why(v) + '<p class="ex">' + mark(v[5]) + '</p><p class="muted tr">' + esc(T.vtr[v[0]]) + "</p>");
      vList.appendChild(d);
    });
    vCount.textContent = T.ui.count.replace("{n}", n);
  }
  if (vList) {
    seg(vFilter, [["all", T.ui.all]].concat(PREFIXES.map(function (p) { return [p, p]; }), FAMILIES.map(function (f) { return [f[0], T.families[f[0]]]; })), function (g) { vGroup = g; drawVerbs(); }, 0);
    vSearch.addEventListener("input", drawVerbs);
    drawVerbs();
  }

  /* ---------- 4. Drill: which prefix? ---------- */
  // [sentence, options, answer, the answer marked up]
  var DRILL = [
    ["Es ist dunkel. Mach bitte das Licht ___.", ["an", "aus", "auf"], "an", "Es ist dunkel. Mach bitte das Licht |an|."],
    ["Ich gehe ins Bett. Mach bitte den Fernseher ___.", ["an", "aus", "zu"], "aus", "Ich gehe ins Bett. Mach bitte den Fernseher |aus|."],
    ["Es ist so warm hier. Mach bitte das Fenster ___.", ["an", "zu", "auf"], "auf", "Es ist so warm hier. Mach bitte das Fenster |auf|."],
    ["Es zieht! Mach bitte die Tür ___.", ["zu", "aus", "ab"], "zu", "Es zieht! Mach bitte die Tür |zu|."],
    ["Der Bus ist da. Steig schnell ___!", ["aus", "ein", "um"], "ein", "Der Bus ist da. Steig schnell |ein|!"],
    ["Das ist meine Haltestelle. Ich steige hier ___.", ["ein", "aus", "ab"], "aus", "Das ist meine Haltestelle. Ich steige hier |aus|."],
    ["Es ist kalt. Zieh dir eine Jacke ___!", ["aus", "ein", "an"], "an", "Es ist kalt. Zieh dir eine Jacke |an|!"],
    ["Beeil dich! Der Zug fährt gleich ___.", ["ab", "an", "zu"], "ab", "Beeil dich! Der Zug fährt gleich |ab|."],
    ["Wir gehen ins Kino. Kommst du ___?", ["nach", "mit", "zu"], "mit", "Wir gehen ins Kino. Kommst du |mit|?"],
    ["Ich bin gerade beschäftigt. Ich rufe dich später ___.", ["an", "ab", "zurück"], "zurück", "Ich bin gerade beschäftigt. Ich rufe dich später |zurück|."],
    ["Das ist alter Müll. Wirf ihn ___!", ["weg", "ab", "aus"], "weg", "Das ist alter Müll. Wirf ihn |weg|!"],
    ["Das ist mein Bruder. Ich stelle ihn dir ___.", ["an", "vor", "zu"], "vor", "Das ist mein Bruder. Ich stelle ihn dir |vor|."],
    ["Der Teller ist noch voll. Iss bitte ___!", ["ab", "aus", "auf"], "auf", "Der Teller ist noch voll. Iss bitte |auf|!"],
    ["Im Urlaub habe ich drei Kilo ___genommen. Die Hose ist zu eng.", ["ab", "zu", "mit"], "zu", "Im Urlaub habe ich drei Kilo |zu|genommen. Die Hose ist zu eng."],
    ["Bitte füllen Sie das Formular ___.", ["ein", "auf", "aus"], "aus", "Bitte füllen Sie das Formular |aus|."],
    ["Kreuzen Sie bitte die richtige Antwort ___.", ["aus", "an", "zu"], "an", "Kreuzen Sie bitte die richtige Antwort |an|."],
    ["Komm ___! Die Tür ist offen.", ["rein", "raus", "runter"], "rein", "Komm |rein|! Die Tür ist offen."],
    ["Setz dich bitte ___!", ["her", "hin", "weg"], "hin", "Setz dich bitte |hin|!"],
    ["Das Glas ist vom Tisch ___gefallen.", ["rauf", "rüber", "runter"], "runter", "Das Glas ist vom Tisch |runter|gefallen."],
    ["Nicht aufhören! Mach ___!", ["weiter", "vorbei", "zusammen"], "weiter", "Nicht aufhören! Mach |weiter|!"],
    ["Halt dich ___! Der Bus fährt los.", ["hoch", "fest", "bei"], "fest", "Halt dich |fest|! Der Bus fährt los."],
    ["Der Kurs findet am Montag ___.", ["teil", "dar", "statt"], "statt", "Der Kurs findet am Montag |statt|."]
  ];
  var dBox = document.getElementById("drill");
  if (dBox) {
    var deck, di, score, answered;
    var say = el("p", "say"), opts = el("div", "opts"), fb = el("p", "fb"), meta = el("div", "meta");
    var cnt = el("span", "muted"), next = el("button", "next", "");
    next.type = "button";
    meta.appendChild(cnt); meta.appendChild(next);
    dBox.appendChild(say); dBox.appendChild(opts); dBox.appendChild(fb); dBox.appendChild(meta);
    function count() { cnt.textContent = T.ui.drillCount.replace("{i}", di + 1).replace("{n}", deck.length).replace("{s}", score); }
    function start() { deck = shuffle(DRILL.map(function (d, i) { return i; })); di = 0; score = 0; drawDrill(); }
    function drawDrill() {
      answered = false;
      var k = deck[di], d = DRILL[k];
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
          fb.innerHTML = (ok ? "✓ " : "✗ ") + T.drillWhy[k] + '<br><span class="muted">' + esc(T.drillTr[k]) + "</span>";
          var last = di === deck.length - 1;
          next.textContent = last ? T.ui.again : T.ui.next;
          next.style.visibility = "visible";
          count();
          if (last) fb.innerHTML += "<br><strong>" + esc(T.ui.final.replace("{s}", score).replace("{n}", deck.length)) + "</strong>";
        });
        opts.appendChild(b);
      });
    }
    next.addEventListener("click", function () { if (di === deck.length - 1) start(); else { di++; drawDrill(); } });
    start();
  }

  /* ---------- 5. Self-check: where does the prefix go? ---------- */
  // [right, wrong]
  var QUIZ = [
    ["Ich rufe dich morgen |an|.", "Ich anrufe dich morgen."],
    ["Ich habe dich gestern |an|gerufen.", "Ich habe dich gestern geanruft."],
    ["…, weil ich jeden Tag früh |auf|stehe.", "…, weil ich stehe jeden Tag früh auf."],
    ["Ich muss morgen früh |auf|stehen.", "Ich muss morgen früh stehe auf."],
    ["Ich habe keine Lust, |auf|zuräumen.", "Ich habe keine Lust, zu aufräumen."],
    ["Wann kommt der Zug |an|?", "Wann ankommt der Zug?"],
    ["Mach bitte die Tür |zu|!", "Zumach bitte die Tür!"],
    ["Ich habe schon |ein|gekauft.", "Ich habe schon geeinkauft."],
    ["Ich verstehe dich nicht.", "Ich stehe dich nicht ver."],
    ["Sie hat den Text ins Deutsche übersetzt.", "Sie hat den Text ins Deutsche übergesetzt."],
    ["Ich habe das Formular |aus|gefüllt.", "Ich habe das Formular geausfüllt."],
    ["Der Kurs findet am Montag |statt|.", "Der Kurs stattfindet am Montag."],
    ["Ich wiederhole den Satz.", "Ich hole den Satz wieder."],
    ["Ich habe sie in Wien |kennen|gelernt.", "Ich habe sie in Wien gekennenlernt."]
  ];
  var qBox = document.getElementById("quiz");
  if (qBox) {
    QUIZ.forEach(function (q, i) {
      var box = el("div", "q");
      var o = el("div", "opts qopts");
      var f = el("p", "fb muted", esc(T.ui.pick));
      shuffle([0, 1]).forEach(function (k) {
        var b = el("button", null, null);
        b.type = "button";
        b.innerHTML = k === 0 ? mark(q[0]) : esc(q[1]);
        b.addEventListener("click", function () {
          [].forEach.call(o.children, function (x) { x.classList.remove("wrong"); });
          if (k === 0) {
            b.classList.add("right");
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
      box.appendChild(el("p", null, esc(T.ui.which)));
      box.appendChild(o);
      box.appendChild(f);
      qBox.appendChild(box);
    });
  }
})();
