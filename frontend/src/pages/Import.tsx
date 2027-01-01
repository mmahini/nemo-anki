import { useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import { readLastDeck, saveLastDeck } from "../lib/lastDeck";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  bulkCreateCards,
  fetchBooks,
  fetchSharedBooks,
  fetchDeckProfile,
  fetchEditableDecks as fetchDecks,
  importAnki,
  type AnkiImportResult,
  importBookLesson,
  parseImport,
  processBookLesson,
  type Book,
  type BookLesson,
  type Deck,
  type DeckProfile,
  type DraftCard,
} from "../auth/api";
import CardEditor from "../components/CardEditor";
import DeckPicker from "../components/DeckPicker";
import ImportGuide, { importGuideSeen, markImportGuideSeen } from "../components/ImportGuide";
import ImportPreview from "../components/ImportPreview";
import { SynonymList } from "../components/SynonymWord";
import { articleClass } from "../lib/article";
import { languageName } from "../lib/languages";
import { getTranslateLang, TRANSLATE_LANGS } from "../lib/translateLang";
import { BOOKS_ENABLED } from "../lib/features";

type Stage = "input" | "review";
type Tab = "paste" | "books" | "anki";
const TABS: Tab[] = BOOKS_ENABLED ? ["paste", "books", "anki"] : ["paste", "anki"];

export default function ImportPage() {
  const { t, i18n } = useTranslation();
  const [tab, setTab] = useState<Tab>("paste");
  const [loadedDecks, setDecks] = useState<Deck[] | null>(null); // null = loading
  const [decksFailed, setDecksFailed] = useState(false);
  const decks = useMemo(() => loadedDecks ?? [], [loadedDecks]);

  const [stage, setStage] = useState<Stage>("input");
  const userId = useAuth().user?.id;
  const [deckId, setDeckId] = useState<number | "">(() => readLastDeck(userId) ?? "");
  // What the target deck's cards look like: its language decides the front,
  // its existing backs decide the language new backs are written in.
  const [profile, setProfile] = useState<DeckProfile | null>(null);
  const [backLang, setBackLang] = useState(getTranslateLang);
  // Language of the card fronts — from the deck, editable (decks saved as
  // "Other" would otherwise be parsed as German).
  const [frontLang, setFrontLang] = useState<"de" | "en" | "">("");
  const [text, setText] = useState("");
  const [drafts, setDrafts] = useState<DraftCard[]>([]);
  // Generated cards open as a flip-through preview; "list" is the bulk editor.
  const [reviewView, setReviewView] = useState<"cards" | "list">("cards");
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Generate / import was pressed: from then on, whatever is still missing is
  // marked on its own field. Each mark goes away as soon as the field is filled.
  const [checked, setChecked] = useState(false);
  const [ankiChecked, setAnkiChecked] = useState(false);
  const deckControl = useRef<HTMLButtonElement>(null);
  const textControl = useRef<HTMLTextAreaElement>(null);
  const fileControl = useRef<HTMLInputElement>(null);
  // Set after a confirmed import: the paste step reopens empty with this
  // success note on top, so the next batch can be pasted right away.
  const [justAdded, setJustAdded] = useState<{ count: number; repeated: number; deck: number; name: string } | null>(null);

  const [books, setBooks] = useState<Book[]>([]);
  const [bookParent, setBookParent] = useState<number | "">("");
  const [added, setAdded] = useState<Record<number, string>>({}); // lessonId -> message
  const [importingLesson, setImportingLesson] = useState<number | null>(null);
  const [processingLesson, setProcessingLesson] = useState<number | null>(null);

  const [ankiFile, setAnkiFile] = useState<File | null>(null);
  const [ankiParent, setAnkiParent] = useState<number | "">("");
  const [ankiBusy, setAnkiBusy] = useState(false);
  const [ankiResult, setAnkiResult] = useState<AnkiImportResult | null>(null);

  // The features guide opens by itself the first time; later from its button.
  const [guideOpen, setGuideOpen] = useState(false);
  useEffect(() => {
    if (importGuideSeen(userId)) return;
    const id = window.setTimeout(() => {
      // Never on top of another popup: it then waits for the next visit.
      if (!document.querySelector('[aria-modal="true"]')) setGuideOpen(true);
    }, 1200);
    return () => window.clearTimeout(id);
  }, [userId]);

  function closeGuide() {
    setGuideOpen(false);
    markImportGuideSeen(userId);
  }
  function trySample(sample: string) {
    closeGuide();
    setText((old) => (old.trim() ? `${old.trimEnd()}\n${sample}` : sample));
    window.setTimeout(() => pointTo(textControl.current), 0);
  }

  function loadDecks() {
    setDecksFailed(false);
    fetchDecks()
      .then(setDecks)
      .catch(() => setDecksFailed(true));
  }

  useEffect(() => {
    loadDecks();
    if (!BOOKS_ENABLED) return;
    Promise.all([fetchBooks(), fetchSharedBooks().catch(() => [] as Book[])])
      .then(([mine, shared]) => {
        const seen = new Set(mine.map((b) => b.id));
        setBooks([...mine, ...shared.filter((b) => !seen.has(b.id))]);
      })
      .catch(() => {});
  }, []);

  const leafDecks = useMemo(() => {
    const parents = new Set(decks.map((d) => d.parent).filter(Boolean));
    return decks.filter((d) => !parents.has(d.id));
  }, [decks]);

  const selectedDeck = leafDecks.find((d) => d.id === deckId);

  // Drop a remembered deck that no longer exists (or became a parent).
  useEffect(() => {
    if (loadedDecks && deckId !== "" && !selectedDeck) setDeckId("");
  }, [loadedDecks, deckId, selectedDeck]);

  const deckMissing = checked && loadedDecks !== null && !selectedDeck;
  const textMissing = checked && !text.trim();
  const fileMissing = ankiChecked && !ankiFile;

  function chooseDeck(id: number | "") {
    setDeckId(id);
    if (id !== "") saveLastDeck(userId, id);
  }
  function addDeck(deck: Deck) {
    setDecks((ds) => [...(ds ?? []), deck]);
  }

  /** Bring a field that still needs something into view, and focus it. */
  function pointTo(el: HTMLElement | null) {
    el?.scrollIntoView({ block: "center" });
    el?.focus({ preventScroll: true });
  }

  useEffect(() => {
    setProfile(null);
    // Only German and English have a parser of their own; any other deck
    // language is "Auto / other" here, as it is in the deck profile.
    const lang = selectedDeck?.language;
    setFrontLang(lang === "de" || lang === "en" ? lang : "");
    if (deckId === "") return;
    let live = true;
    fetchDeckProfile(Number(deckId))
      .then((p) => {
        if (!live) return;
        setProfile(p);
        if (p.back_language) setBackLang(p.back_language);
        setFrontLang(p.front_language || p.language || "");
      })
      .catch(() => {});
    return () => {
      live = false;
    };
    // justAdded: re-read the profile after an import so its card count and
    // samples include the cards just added.
  }, [deckId, justAdded]);

  const frontLangName = (lang: string) =>
    lang === "de" ? t("common.german") : lang === "en" ? t("common.english") : t("import.languageAuto");

  async function onParse() {
    if (busy) return;
    if (!text.trim() || !selectedDeck) {
      setChecked(true);
      pointTo(selectedDeck ? textControl.current : deckControl.current);
      return;
    }
    setChecked(false);
    setBusy(true);
    setError(null);
    setJustAdded(null);
    try {
      const res = await parseImport({ text, language: frontLang, back_language: backLang });
      setDrafts(res.cards);
      setSource(res.source);
      setReviewView("cards");
      setStage("review");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  function updateDraft(i: number, next: DraftCard) {
    setDrafts((d) => d.map((c, idx) => (idx === i ? next : c)));
  }
  function removeDraft(i: number) {
    setDrafts((d) => d.filter((_, idx) => idx !== i));
  }

  async function onProceed() {
    if (!deckId || drafts.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await bulkCreateCards(Number(deckId), drafts);
      setJustAdded({ count: res.created, repeated: res.repeated ?? 0, deck: res.deck, name: selectedDeck?.name ?? "" });
      setText("");
      setDrafts([]);
      setSource("");
      setStage("input");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  function patchLesson(bookId: number, updated: BookLesson) {
    setBooks((bs) =>
      bs.map((b) =>
        b.id !== bookId ? b : { ...b, lessons: b.lessons.map((l) => (l.id === updated.id ? updated : l)) },
      ),
    );
  }

  async function processLesson(book: Book, lessonId: number) {
    setProcessingLesson(lessonId);
    setError(null);
    try {
      patchLesson(book.id, await processBookLesson(book.id, lessonId));
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setProcessingLesson(null);
    }
  }

  async function addLesson(book: Book, lessonId: number) {
    setImportingLesson(lessonId);
    setError(null);
    try {
      const res = await importBookLesson(book.id, lessonId, bookParent === "" ? null : Number(bookParent));
      setAdded((a) => ({ ...a, [lessonId]: t("import.addedCards", { count: res.cards }) }));
      fetchDecks().then(setDecks).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setImportingLesson(null);
    }
  }

  async function onImportAnki() {
    if (ankiBusy) return;
    if (!ankiFile) {
      setAnkiChecked(true);
      pointTo(fileControl.current);
      return;
    }
    setAnkiChecked(false);
    setAnkiBusy(true);
    setError(null);
    setAnkiResult(null);
    try {
      const res = await importAnki(ankiFile, ankiParent === "" ? null : Number(ankiParent));
      setAnkiResult(res);
      setAnkiFile(null);
      fetchDecks().then(setDecks).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setAnkiBusy(false);
    }
  }

  const stepLabel = (n: number, label: string) => (
    <>
      <span className="import__step">{n.toLocaleString(i18n.language)}</span>
      {label}
    </>
  );

  return (
    <div className="import">
      <div className="import__head">
        <div className="import__titlerow">
          <h1>{t("import.title")}</h1>
          {/* Reached from the deck list rather than the nav, so it needs its own
              way back — otherwise this page is a dead end on mobile. */}
          <Link className="btn btn--ghost btn--sm" to="/app/decks">
            {t("decks.backBtn")}
          </Link>
        </div>
        <div className="segmented" role="group" aria-label={t("import.title")}>
          {TABS.map((key) => (
            <button
              key={key}
              className={`segmented__btn ${tab === key ? "segmented__btn--on" : ""}`}
              aria-pressed={tab === key}
              onClick={() => setTab(key)}
            >
              {t(`import.tabs.${key}`)}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="panel panel--error">{error}</div>}
      {justAdded && tab === "paste" && stage === "input" && (
        <div className="panel panel--success import__added" role="status">
          <span>
            {(justAdded.count > 0 || justAdded.repeated === 0) &&
              t("import.addedNotice", { count: justAdded.count, deck: justAdded.name })}{" "}
            {justAdded.repeated > 0 && t("import.repeatedNotice", { n: justAdded.repeated, deck: justAdded.name })}
          </span>
          <Link className="btn btn--ghost btn--sm" to={`/app/decks/${justAdded.deck}`}>
            {t("import.openDeck")}
          </Link>
        </div>
      )}

      {tab === "paste" ? (
        stage === "input" ? (
          <div className="import__input">
            <div className="import__target">
              <DeckPicker
                label={stepLabel(1, t("import.targetDeck"))}
                decks={loadedDecks}
                options={leafDecks}
                value={deckId}
                onSelect={chooseDeck}
                onCreated={(deck) => {
                  addDeck(deck);
                  chooseDeck(deck.id);
                }}
                error={deckMissing ? t(decks.length ? "import.chooseDeckFirst" : "import.createDeckFirst") : null}
                loadFailed={decksFailed}
                onRetry={loadDecks}
                controlRef={deckControl}
              />

              {selectedDeck && (
                <div className="import__deckinfo">
                  <div className="import__langs">
                    <label className="import__lang">
                      <span className="import__langkey">{t("import.frontLang")}</span>
                      <select
                        className="input input--sm"
                        value={frontLang}
                        onChange={(e) => setFrontLang(e.target.value as "de" | "en" | "")}
                      >
                        {(["de", "en", ""] as const).map((l) => (
                          <option key={l} value={l}>{frontLangName(l)}</option>
                        ))}
                      </select>
                    </label>
                    <span className="import__langarrow" aria-hidden>→</span>
                    <label className="import__lang">
                      <span className="import__langkey">{t("import.backLang")}</span>
                      <select
                        className="input input--sm"
                        value={backLang}
                        onChange={(e) => setBackLang(e.target.value)}
                      >
                        {[...new Set([backLang, ...TRANSLATE_LANGS])].map((l) => (
                          <option key={l} value={l}>{languageName(l, i18n.language)}</option>
                        ))}
                      </select>
                    </label>
                    {profile && (
                      <span className="import__langnote">
                        {profile.back_language ? t("import.backLangGuessed") : t("import.deckEmpty")}
                      </span>
                    )}
                  </div>
                  {profile && profile.samples.length > 0 && (
                    <div className="import__samples">
                      <span className="import__samplehead">
                        {t("import.deckSamples")} <span className="import__samplecount">({t("import.deckCount", { count: profile.card_count })})</span>
                      </span>
                      <ul>
                        {profile.samples.map((c, i) => (
                          <li key={i} className="import__sample">
                            <span dir="ltr">
                              <span className={`import__samplefront ${c.article !== "none" ? articleClass(c.article) : ""}`}>
                                {c.front}
                              </span>
                              <SynonymList items={c.synonyms ?? []} />
                            </span>
                            <span className="import__samplesep" aria-hidden>│</span>
                            <span className="import__sampleback" dir="auto">{c.back}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
            <div className="import__textbar">
              <label className="deckpick__heading" htmlFor="import-text">{stepLabel(2, t("import.textLabel"))}</label>
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => setGuideOpen(true)}>
                💡 {t("importGuide.title")}
              </button>
            </div>
            <textarea
              id="import-text"
              ref={textControl}
              className={`import__textarea ${textMissing ? "input--invalid" : ""}`}
              aria-invalid={textMissing}
              aria-describedby={textMissing ? "import-text-error" : undefined}
              dir="auto"
              placeholder={t("import.textPlaceholder")}
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={14}
            />
            {textMissing && (
              <p className="deckpick__error" id="import-text-error" role="alert">{t("import.textMissing")}</p>
            )}
            {guideOpen && <ImportGuide onClose={closeGuide} onTry={trySample} />}
            <button className="btn btn--primary btn--lg" disabled={busy} onClick={onParse}>
              {busy ? t("import.generating") : t("import.generateBtn")}
            </button>
          </div>
        ) : (
          <div className="import__review">
            <div className="import__reviewbar">
              <div>
                <strong>{t("import.draftCards", { count: drafts.length })}</strong>{" "}
                <span className="import__intodeck">{t("import.into", { deck: selectedDeck?.full_name ?? "" })}</span>
                <span className="import__source"> {t("import.via", { source })}</span>
              </div>
              <div className="segmented" role="group">
                {(["cards", "list"] as const).map((v) => (
                  <button
                    key={v}
                    className={`segmented__btn ${reviewView === v ? "segmented__btn--on" : ""}`}
                    aria-pressed={reviewView === v}
                    onClick={() => setReviewView(v)}
                  >
                    {t(v === "cards" ? "import.viewCards" : "import.viewList")}
                  </button>
                ))}
              </div>
            </div>

            {source.startsWith("fallback") && (
              <div className="panel import__aiwarn" role="status">
                {t("import.aiFallback", {
                  missing: drafts.filter((d) => !d.back.trim()).length,
                })}
              </div>
            )}

            {reviewView === "cards" ? (
              <ImportPreview drafts={drafts} backLanguage={backLang} onChange={updateDraft} onRemove={removeDraft} />
            ) : (
              <ul className="import__list">
                {drafts.map((d, i) => (
                  <li key={i} className="import__item">
                    <CardEditor value={d} onChange={(next) => updateDraft(i, next)} compact backLanguage={backLang} />
                    <button className="cardrow__del" onClick={() => removeDraft(i)}>✕</button>
                  </li>
                ))}
              </ul>
            )}

            {/* Nothing is saved until this final confirmation. */}
            <div className="import__confirmbar">
              <button className="btn btn--ghost" onClick={() => setStage("input")}>{t("import.backBtn")}</button>
              <button
                className="btn btn--primary btn--lg"
                disabled={busy || !selectedDeck || drafts.length === 0}
                onClick={onProceed}
              >
                {busy
                  ? t("import.adding")
                  : t("import.confirmBtn", { count: drafts.length, deck: selectedDeck?.name ?? "" })}
              </button>
            </div>
          </div>
        )
      ) : tab === "books" ? (
        <div className="import__books">
          <div className="import__parentbar">
            <DeckPicker
              label={t("import.addBookDecksUnder")}
              decks={loadedDecks}
              options={decks}
              value={bookParent}
              onSelect={setBookParent}
              onCreated={(deck) => {
                addDeck(deck);
                setBookParent(deck.id);
              }}
              noneLabel={t("decks.topLevel")}
              loadFailed={decksFailed}
              onRetry={loadDecks}
            />
          </div>

          {books.length === 0 ? (
            <div className="panel">
              {t("import.noBooks")} <Link to="/app/books">{t("nav.books")}</Link>.
            </div>
          ) : (
            books.map((b) => (
              <div key={b.id} className="bookblock">
                <div className="bookblock__banner" style={{ background: b.color }}>
                  <span className="bookcard__title">{b.title}</span>
                  <span className="bookcard__langs">
                    {(b.source_language || "?").toUpperCase()} → {b.translation_language} · {b.lesson_count} {t("books.lessons")}
                    {!b.is_owner && ` · ${t("books.sharedBy", { email: b.owner_email })}`}
                  </span>
                </div>
                <ul className="bookblock__lessons">
                  {b.lessons.map((l) => (
                    <li key={l.id} className="bookblock__lesson">
                      <span className="bookblock__ltitle">{l.title}</span>
                      {l.processed ? (
                        <span className="bookblock__count">{l.card_count} {t("import.vocab")}</span>
                      ) : (
                        <span className="bookblock__count bookblock__count--todo">{t("import.notProcessed")}</span>
                      )}
                      {added[l.id] ? (
                        <span className="bookblock__added">{added[l.id]}</span>
                      ) : l.processed ? (
                        <button
                          className="btn btn--primary btn--sm"
                          disabled={importingLesson === l.id || l.card_count === 0}
                          onClick={() => addLesson(b, l.id)}
                        >
                          {importingLesson === l.id ? t("import.adding") : t("import.add")}
                        </button>
                      ) : (
                        <button
                          className="btn btn--ghost btn--sm"
                          disabled={processingLesson === l.id}
                          onClick={() => processLesson(b, l.id)}
                        >
                          {processingLesson === l.id ? t("import.processing") : t("import.process")}
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="import__anki">
          <div className="panel import__ankiform">
            <p className="import__ankihelp">
              {t("import.ankiHelp")}
            </p>
            <DeckPicker
              label={t("import.ankiParentLabel")}
              decks={loadedDecks}
              options={decks}
              value={ankiParent}
              onSelect={setAnkiParent}
              onCreated={(deck) => {
                addDeck(deck);
                setAnkiParent(deck.id);
              }}
              noneLabel={t("decks.topLevel")}
              loadFailed={decksFailed}
              onRetry={loadDecks}
            />
            <label className={`books__row books__row--file ${fileMissing ? "import__file--invalid" : ""}`}>
              <span className="books__or">{t("import.ankiPackageLabel")}</span>
              <input
                ref={fileControl}
                aria-invalid={fileMissing}
                aria-describedby={fileMissing ? "import-file-error" : undefined}
                type="file"
                accept=".apkg,.colpkg"
                onChange={(e) => {
                  setAnkiFile(e.target.files?.[0] ?? null);
                  setAnkiResult(null);
                }}
              />
            </label>
            {fileMissing && (
              <p className="deckpick__error" id="import-file-error" role="alert">{t("import.fileMissing")}</p>
            )}
            <button className="btn btn--primary btn--lg" disabled={ankiBusy} onClick={onImportAnki}>
              {ankiBusy
                ? t("import.ankiImporting")
                : ankiFile
                ? t("import.ankiImportBtn", { name: ankiFile.name })
                : t("import.ankiImport")}
            </button>
            {ankiResult && (
              <div className="panel import__ankiresult">
                {t("import.ankiSuccess", {
                  cards: ankiResult.cards,
                  notes: ankiResult.notes,
                  reversed: ankiResult.reversed,
                  decks: ankiResult.decks,
                })}{" "}
                <Link to="/app/decks">{t("import.goStudy")}</Link>
                {(ankiResult.repeated ?? 0) > 0 && (
                  <div>{t("import.ankiRepeated", { n: ankiResult.repeated })}</div>
                )}
                {ankiResult.truncated && (
                  <div className="import__ankiwarn">
                    {t("import.ankiTruncated", { max: ankiResult.max_notes.toLocaleString() })}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
