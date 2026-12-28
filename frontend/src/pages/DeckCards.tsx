import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  colourizeCard,
  deleteCard,
  deleteDeck,
  fetchCardForReview,
  findCardImage,
  fetchCards,
  fetchDecks,
  generateMnemonic,
  updateCard,
  type Card,
  type Deck,
  type DraftCard,
} from "../auth/api";
import { limitLanguageName } from "../lib/languages";

import CardEditor from "../components/CardEditor";
import CardImages from "../components/CardImages";
import DeckTree from "../components/DeckTree";
import ShareDeck from "../components/ShareDeck";
import GermanText from "../components/GermanText";
import { SynonymList } from "../components/SynonymWord";
import { articleClass } from "../lib/article";
import { accentFor, decksBelow } from "../lib/decks";
import { CARD_IMAGE_SEARCH_ENABLED } from "../lib/features";

/** The card's front, coloured by gender where it makes sense, on one line. */
function FrontText({ card }: { card: Card }) {
  if (card.card_type === "vocab") {
    return (
      <>
        <span className={articleClass(card.article)}>{card.front}</span>
        <SynonymsSuffix card={card} />
      </>
    );
  }
  if (card.card_type === "sentence") {
    return <GermanText text={card.front} lang={card.language} genders={card.genders} />;
  }
  return (
    <>
      {card.front}
      <SynonymsSuffix card={card} />
    </>
  );
}

function SynonymsSuffix({ card }: { card: Card }) {
  return <SynonymList items={card.synonyms ?? []} />;
}

function toDraft(c: Card): DraftCard {
  return {
    card_type: c.card_type,
    language: c.language as any,
    front: c.front,
    back: c.back,
    reading: c.reading,
    article: c.article,
    plural: c.plural,
    example: c.example,
    notes: c.notes,
    table: c.table,
    genders: c.genders,
    conjugations: c.conjugations ?? [],
    tags: c.tags,
    synonyms: c.synonyms ?? [],
    grammar_hints: c.grammar_hints ?? [],
    word_order: c.word_order ?? {},
  };
}

const PAGE_SIZE = 25;

const icon = { viewBox: "0 0 24 24", width: 18, height: 18, fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;

function IconTarget() {
  return <svg {...icon}><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></svg>;
}
function IconPlus() {
  return <svg {...icon}><path d="M12 5v14M5 12h14" /></svg>;
}
function IconShare() {
  return <svg {...icon}><path d="M12 15V4M8 7.5L12 3.5l4 4M5 12v7a1 1 0 001 1h12a1 1 0 001-1v-7" /></svg>;
}

export default function DeckCards() {
  const { deckId } = useParams();
  const navigate = useNavigate();
  const { t, i18n } = useTranslation();
  const id = Number(deckId);
  const [deck, setDeck] = useState<Deck | null>(null);
  const [allDecks, setAllDecks] = useState<Deck[]>([]);
  const [cards, setCards] = useState<Card[]>([]);
  const [count, setCount] = useState(0);
  const [numPages, setNumPages] = useState(1);
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState<DraftCard | null>(null);
  const [sharing, setSharing] = useState(false);
  const [decksLoaded, setDecksLoaded] = useState(false);
  // Set by the share-link page the first time it brings someone here.
  const location = useLocation();
  const justJoined = !!(location.state as { joined?: boolean } | null)?.joined;
  const [colourCard, setColourCard] = useState<number | null>(null);
  const [findCard, setFindCard] = useState<number | null>(null);
  const [mnemonicCard, setMnemonicCard] = useState<number | null>(null);

  useEffect(() => {
    setPage(1);
    setQuery("");
    setSearch("");
  }, [id]);

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(query.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [query]);

  // The deck list (names, counts, sub-decks) only changes when the deck does or
  // cards are added/removed — not on every page turn, search or edit. It used
  // to be refetched with every card page, which made the list feel sluggish.
  const loadDecks = useCallback(async () => {
    const decks = await fetchDecks();
    setDeck(decks.find((d) => d.id === id) ?? null);
    setAllDecks(decks);
    setDecksLoaded(true);
  }, [id]);

  useEffect(() => {
    loadDecks().catch(() => {});
  }, [loadDecks]);

  const load = useCallback(async () => {
    setLoading(true);
    const res = await fetchCards(id, { page, pageSize: PAGE_SIZE, q: search || undefined });
    if (res.results.length === 0 && res.count > 0 && page > 1) {
      setPage((p) => Math.max(1, Math.min(p - 1, res.num_pages)));
      return;
    }
    setCards(res.results);
    setCount(res.count);
    setNumPages(res.num_pages || 1);
    setLoading(false);
  }, [id, page, search]);

  useEffect(() => {
    load();
  }, [load]);

  function startEdit(c: Card) {
    setEditing(c.id);
    setDraft(toDraft(c));
  }

  async function saveEdit(cardId: number) {
    if (!draft) return;
    const updated = await updateCard(cardId, draft);
    // Patch the row in place rather than refetching the whole page.
    setCards((cs) => cs.map((c) => (c.id === cardId ? { ...c, ...updated } : c)));
    setEditing(null);
    setDraft(null);
  }

  async function remove(cardId: number, confirm = false) {
    if (confirm && !window.confirm(t("cardEditor.confirmDeleteCard"))) return;
    try {
      await deleteCard(cardId);
    } catch {
      window.alert(t("cardEditor.errDelete"));
      return;
    }
    if (editing === cardId) {
      setEditing(null);
      setDraft(null);
    }
    setCards((cs) => cs.filter((c) => c.id !== cardId));
    setCount((n) => Math.max(0, n - 1));
    // Refill the page and refresh the deck counts in the background.
    load();
    loadDecks().catch(() => {});
  }

  /** Images changed: refresh just that card's photos. */
  async function refreshCardImages(cardId: number) {
    const fresh = await fetchCardForReview(cardId).catch(() => null);
    if (fresh) setCards((cs) => cs.map((c) => (c.id === cardId ? { ...c, images: fresh.images } : c)));
  }

  async function colouriseOne(cardId: number) {
    setColourCard(cardId);
    try {
      const updated = await colourizeCard(cardId);
      setCards((cs) => cs.map((c) => (c.id === cardId ? updated : c)));
    } finally {
      setColourCard(null);
    }
  }

  async function findImageOne(cardId: number) {
    setFindCard(cardId);
    try {
      await findCardImage(cardId);
      await refreshCardImages(cardId);
    } catch {
      window.alert(t("common.error"));
    } finally {
      setFindCard(null);
    }
  }

  async function mnemonicOne(card: Card) {
    if (card.mnemonic) {
      window.alert(card.mnemonic);
      return;
    }
    setMnemonicCard(card.id);
    try {
      const updated = await generateMnemonic(card.id);
      setCards((cs) => cs.map((c) => (c.id === card.id ? updated : c)));
      window.alert(updated.mnemonic || t("common.error"));
    } catch (err) {
      window.alert(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setMnemonicCard(null);
    }
  }

  /** A viewer takes the shared deck off their own list. */
  async function leave() {
    if (!deck || !window.confirm(t("decks.confirmLeave", { name: deck.name }))) return;
    try {
      await deleteDeck(id);
      navigate("/app/decks");
    } catch (err) {
      window.alert(err instanceof Error ? err.message : t("common.error"));
    }
  }

  if (!deck) {
    return <div className="panel">{t(decksLoaded ? "deckCards.notFound" : "deckCards.loading")}</div>;
  }

  const viewOnly = deck.view_only;
  const waiting = deck.counts.new + deck.counts.learning + deck.counts.due;
  const subdecks = decksBelow(allDecks, id).length;
  const path = deck.full_name.split("::").slice(0, -1).join(" › ");
  // The one thing to do here: study what's waiting; with nothing in the deck
  // yet, add to it.
  const empty = deck.card_count === 0;

  return (
    <div className="browse">
      <Link className="deckhero__back" to={deck.parent ? `/app/decks/${deck.parent}` : "/app/decks"}>
        {deck.parent ? `${t("deckCards.backArrow")} ${allDecks.find((d) => d.id === deck.parent)?.name ?? ""}` : t("decks.backBtn")}
      </Link>

      {justJoined && <p className="deckhero__joined" role="status">✓ {t("deckCards.joined")}</p>}

      <header className="deckhero" style={{ "--deck-accent": accentFor(deck) } as React.CSSProperties}>
        <div className="deckhero__top">
          {deck.language && <span className={`flag flag--${deck.language}`}>{deck.language}</span>}
          {path && <span className="deckhero__path" dir="auto">{path}</span>}
          {viewOnly && <span className="viewonly">{t("decks.viewOnly")}</span>}
        </div>
        <h1 className="deckhero__name" dir="auto">{deck.name}</h1>
        <p className="deckhero__meta">
          {t("deckCards.cardCount", { count: deck.card_count })}
          {subdecks > 0 && <> · {t("decks.subdeckCount", { count: subdecks })}</>}
          {deck.counts.unseen > 0 && <> · {t("decks.unseen", { count: deck.counts.unseen })}</>}
        </p>

        {!empty && (
          <dl className="deckhero__counts">
            {([["new", "new", "new"], ["learn", "learning", "learning"], ["due", "due", "due"]] as const).map(
              ([cls, key, label]) => (
                <div key={key} className={`deckstat deckstat--${cls}${deck.counts[key] === 0 ? " is-zero" : ""}`}>
                  <dt>{t(`decks.legend.${label}`)}</dt>
                  <dd>{deck.counts[key]}</dd>
                </div>
              ),
            )}
          </dl>
        )}

        {/* Most of the deck is still to come: say why, and where to change it.
            Not on a deck that is someone else's to study. */}
        {(deck.is_owner || deck.view_only) && deck.counts.unseen > deck.counts.new && (
          <p className="deckhero__limit">
            <span>
              {t("deckCards.newLimit", {
                language: limitLanguageName(deck.limits.language, i18n.language, t),
                max: deck.limits.new_per_day,
              })}
            </span>
            <Link to={`/app/settings?language=${deck.limits.language}`}>{t("deckCards.changeLimit")}</Link>
          </p>
        )}

        <div className="deckhero__actions">
          {!empty && (
            <button
              className="btn btn--primary deckhero__study"
              disabled={waiting === 0}
              onClick={() => navigate(`/app/study/${id}`)}
            >
              {waiting > 0 ? t("deckCards.studyCount", { count: waiting }) : t("deckCards.nothingDue")}
            </button>
          )}
          {!empty && (
            <button
              className="btn btn--ghost deckhero__act"
              onClick={() => navigate(`/app/study/${id}/custom`)}
              title={t("deckCards.customReviewHint")}
            >
              <IconTarget />
              {t("deckCards.customReview")}
            </button>
          )}
          {!viewOnly && (
            <>
              <Link
                to={`/app/decks/${id}/add`}
                className={`btn ${empty ? "btn--primary deckhero__study" : "btn--ghost deckhero__act"}`}
              >
                <IconPlus />
                {t("deckCards.addCard")}
              </Link>
              <button className="btn btn--ghost deckhero__act" aria-haspopup="dialog" onClick={() => setSharing(true)}>
                <IconShare />
                {t("decks.shareBtn")}
              </button>
            </>
          )}
        </div>

        {viewOnly && (
          <p className="deckhero__note">
            <span>{t(deck.orphaned ? "deckCards.orphanedNote" : "deckCards.viewOnlyNote")}</span>
            {deck.parent === null && (
              <button className="deckhero__leave" onClick={leave}>{t("deckCards.leave")}</button>
            )}
          </p>
        )}
      </header>

      {allDecks.some((d) => d.parent === id) && (
        <div className="subdecks">
          <h2 className="subdecks__title">{t("deckCards.subdecks")}</h2>
          <DeckTree
            decks={allDecks}
            rootId={id}
            onChanged={() => {
              loadDecks().catch(() => {});
              load();
            }}
          />
        </div>
      )}

      {(count > 0 || search) && (
        <div className="browse__search">
          <input
            className="input"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("deckCards.searchPlaceholder")}
            aria-label={t("deckCards.searchPlaceholder")}
          />
          {search && (
            <span className="browse__searchcount">
              {t("deckCards.searchResults", { count })}
            </span>
          )}
        </div>
      )}

      {cards.length === 0 ? (
        loading ? null : search ? (
          <div className="panel">{t("deckCards.noMatch", { search })}</div>
        ) : (
          <div className="panel deckempty">
            <h2>{t("deckCards.noCards")}</h2>
            {viewOnly ? (
              <p>{t("deckCards.noCardsViewer")}</p>
            ) : (
              <>
                <p>{t("deckCards.noCardsHint")}</p>
                <Link className="btn btn--ghost" to="/app/import">{t("import.title")}</Link>
              </>
            )}
          </div>
        )
      ) : (
        <ul className="cardrows">
          {cards.map((c) => (
            <li key={c.id} className="cardrow">
              {editing === c.id && draft ? (
                <div className="cardrow__edit">
                  <CardEditor value={draft} onChange={setDraft} />
                  <CardImages card={c} onChange={() => refreshCardImages(c.id)} />
                  <div className="cardrow__editactions">
                    <button className="btn btn--primary btn--sm" onClick={() => saveEdit(c.id)}>{t("deckCards.saveBtn")}</button>
                    <button className="btn btn--ghost btn--sm" onClick={() => setEditing(null)}>{t("deckCards.cancelBtn")}</button>
                    <button className="btn btn--ghost btn--sm btn--danger cardrow__editdelete" onClick={() => remove(c.id, true)}>
                      {t("cardEditor.deleteCard")}
                    </button>
                  </div>
                </div>
              ) : (
                <div
                  className="cardrow__view"
                  onClick={() => (viewOnly ? navigate(`/app/study/card/${c.id}`) : startEdit(c))}
                >
                  {(c.images?.length ?? 0) > 0 && (
                    <img className="cardrow__thumb" src={c.images![0].url} alt="" loading="lazy" />
                  )}
                  <div className="cardrow__text">
                    <span className="cardrow__front" dir="auto"><FrontText card={c} /></span>
                    <span className="cardrow__back" dir="auto">{c.back}</span>
                  </div>
                  <div className="cardrow__tags">
                    <span className="badge">{t(`deckCards.type.${c.card_type}`)}</span>
                    {c.has_reverse && <span className="badge badge--rev" title={t("deckCards.bothWaysTitle")}>⇄</span>}
                    <span className={`state state--${c.state}`}>
                      {t(`customReview.state.${c.state === "relearning" ? "learning" : c.state}`)}
                    </span>
                  </div>
                  <div className="cardrow__acts" onClick={(e) => e.stopPropagation()}>
                    <button
                      className="cardrow__act cardrow__act--go"
                      title={t("deckCards.reviewBtn")}
                      aria-label={t("deckCards.reviewBtn")}
                      onClick={() => navigate(`/app/study/card/${c.id}`)}
                    >
                      ▶
                    </button>
                    {!viewOnly && CARD_IMAGE_SEARCH_ENABLED && c.card_type === "vocab" && (
                      <button
                        className="cardrow__act"
                        title={(c.images?.length ?? 0) > 0 ? "Find a different image (regenerate)" : "Auto-find an image for this card"}
                        disabled={findCard === c.id}
                        onClick={() => findImageOne(c.id)}
                      >
                        {findCard === c.id ? "…" : "🖼️"}
                      </button>
                    )}
                    {!viewOnly && (
                      <button
                        className="cardrow__act"
                        title={t("deckCards.colouriseCardTitle")}
                        aria-label={t("deckCards.colouriseCardTitle")}
                        disabled={colourCard === c.id}
                        onClick={() => colouriseOne(c.id)}
                      >
                        {colourCard === c.id ? "…" : "🎨"}
                      </button>
                    )}
                    {(!viewOnly || c.mnemonic) && (
                      <button
                        className="cardrow__act"
                        title={c.mnemonic ? t("deckCards.mnemonicShowTitle") : t("deckCards.mnemonicCardTitle")}
                        aria-label={c.mnemonic ? t("deckCards.mnemonicShowTitle") : t("deckCards.mnemonicCardTitle")}
                        disabled={mnemonicCard === c.id}
                        onClick={() => mnemonicOne(c)}
                      >
                        {mnemonicCard === c.id ? "…" : "🧠"}
                      </button>
                    )}
                    {!viewOnly && (
                      <button
                        className="cardrow__act cardrow__act--del"
                        title={t("cardEditor.deleteCard")}
                        aria-label={t("cardEditor.deleteCard")}
                        onClick={() => remove(c.id)}
                      >
                        ✕
                      </button>
                    )}
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {numPages > 1 && (
        <div className="pager">
          <button
            className="btn btn--ghost btn--sm"
            disabled={page <= 1 || loading}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            {t("deckCards.prevBtn")}
          </button>
          <span className="pager__info">
            {t("deckCards.pageInfo", { page, total: numPages })}
          </span>
          <button
            className="btn btn--ghost btn--sm"
            disabled={page >= numPages || loading}
            onClick={() => setPage((p) => Math.min(numPages, p + 1))}
          >
            {t("deckCards.nextBtn")}
          </button>
        </div>
      )}

      {sharing && (
        <ShareDeck
          deck={deck}
          onClose={() => setSharing(false)}
          onChanged={(updated) => setDeck((d) => d && { ...d, shared_with: updated.shared_with })}
        />
      )}
    </div>
  );
}
