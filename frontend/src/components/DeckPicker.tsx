import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { useTranslation } from "react-i18next";

import { ApiError, createDeck, type Deck } from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import Modal from "./Modal";

const PHONE = "(max-width: 640px)"; // same breakpoint as the Modal sheet
const SEARCH_FROM = 8; // fewer decks than this fit without a search box

function usePhone(): boolean {
  const [phone, setPhone] = useState(() => window.matchMedia(PHONE).matches);
  useEffect(() => {
    const mq = window.matchMedia(PHONE);
    const on = () => setPhone(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return phone;
}

/** Tree order, with "Lesson 2" before "Lesson 10". */
const byName = (a: Deck, b: Deck) => a.full_name.localeCompare(b.full_name, undefined, { numeric: true });

/** "German::A1::Lesson 1" → "German › A1" (empty for a top-level deck). */
const parentPath = (d: Deck) => d.full_name.split("::").slice(0, -1).join(" › ");

/** Deck name with its parents above it, so equal names stay tellable apart. */
function DeckLabel({ deck }: { deck: Deck }) {
  const path = parentPath(deck);
  return (
    <span className="deckpick__label">
      {path && <span className="deckpick__path"><bdi>{path}</bdi></span>}
      <span className="deckpick__name"><bdi>{deck.name}</bdi></span>
    </span>
  );
}

/**
 * Pick a deck, or create one on the spot. The list opens as a dropdown under
 * the field on wide screens and as a bottom sheet on phones; the "new deck"
 * form replaces the list in the same panel, and the new deck is selected.
 */
export default function DeckPicker({
  label,
  decks,
  options,
  value,
  onSelect,
  onCreated,
  noneLabel,
  error,
  loadFailed,
  onRetry,
  controlRef,
}: {
  label: ReactNode;
  /** All of the user's decks; null while they load. */
  decks: Deck[] | null;
  /** The decks that can be chosen here. */
  options: Deck[];
  value: number | "";
  onSelect: (id: number | "") => void;
  /** A deck was created: add it to the list and select it. */
  onCreated: (deck: Deck) => void;
  /** Makes the choice optional: the first row, meaning "no deck". */
  noneLabel?: string;
  /** Shown under the field, which turns red. */
  error?: string | null;
  loadFailed?: boolean;
  onRetry?: () => void;
  /** The button to focus when the choice is missing. */
  controlRef?: RefObject<HTMLButtonElement>;
}) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const phone = usePhone();
  const id = useId();
  const [view, setView] = useState<"closed" | "list" | "create">("closed");

  const ownRef = useRef<HTMLButtonElement>(null);
  const trigger = controlRef ?? ownRef;
  const root = useRef<HTMLDivElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const nameInput = useRef<HTMLInputElement>(null);
  const refocus = useRef(false);

  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  const [name, setName] = useState("");
  const [parent, setParent] = useState<number | "">("");
  const [language, setLanguage] = useState<"de" | "en" | "">("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const all = useMemo(
    () => [...(decks ?? [])].sort(byName),
    [decks],
  );
  const selected = options.find((d) => d.id === value);
  const noDecks = decks !== null && decks.length === 0;
  const searchable = options.length >= SEARCH_FROM;

  // null is the "no deck" row.
  const rows = useMemo<(Deck | null)[]>(() => {
    const q = query.trim().toLowerCase();
    const found = options
      .filter((d) => d.full_name.toLowerCase().includes(q))
      .sort(byName);
    return noneLabel && !q ? [null, ...found] : found;
  }, [options, query, noneLabel]);

  function close(focusTrigger = true) {
    refocus.current = focusTrigger;
    setView("closed");
  }

  function openList() {
    const sorted = [...options].sort(byName);
    const at = sorted.findIndex((d) => d.id === value) + (noneLabel ? 1 : 0);
    setQuery("");
    setActive(Math.max(0, at));
    setView("list");
  }

  function openCreate(startName = "") {
    const learning = (user?.learning_languages ?? []).filter((l) => l === "de" || l === "en");
    setName(startName);
    setParent("");
    setLanguage(learning.length === 1 ? (learning[0] as "de" | "en") : "");
    setCreateError(null);
    setView("create");
  }

  function pick(row: Deck | null) {
    onSelect(row ? row.id : "");
    close();
  }

  // Put focus where the keyboard is needed next. On phones the list gets it
  // rather than the search box, so the on-screen keyboard doesn't cover it.
  useEffect(() => {
    if (view === "create") nameInput.current?.focus();
    else if (view === "list") (phone ? list.current : search.current ?? list.current)?.focus({ preventScroll: true });
    else if (refocus.current) {
      refocus.current = false;
      trigger.current?.focus();
    }
    if (view !== "closed") pop.current?.scrollIntoView({ block: "nearest" });
  }, [view, phone, trigger]);

  useEffect(() => {
    if (view === "list") document.getElementById(`${id}-row-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [view, active, id, rows]);

  // Dropdown only: a click elsewhere closes it (the sheet has its backdrop).
  // Not while a deck is being named, so a stray click can't lose the form.
  useEffect(() => {
    if (view !== "list" || phone) return;
    const onDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) close(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [view, phone]);

  function onListKey(e: KeyboardEvent) {
    if (e.nativeEvent.isComposing) return;
    const last = rows.length - 1;
    const inSearch = e.target === search.current;
    if (e.key === "ArrowDown") setActive((a) => Math.min(last, a + 1));
    else if (e.key === "ArrowUp") setActive((a) => Math.max(0, a - 1));
    else if (e.key === "Home" && !inSearch) setActive(0);
    else if (e.key === "End" && !inSearch) setActive(last);
    else if (e.key === "Enter" || (e.key === " " && !inSearch)) {
      if (active <= last) pick(rows[active]);
    } else return;
    e.preventDefault();
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    if (creating) return;
    const clean = name.trim();
    const fail = (msg: string) => {
      setCreateError(msg);
      nameInput.current?.focus();
    };
    if (!clean) return fail(t("deckPicker.nameMissing"));
    const parentId = parent === "" ? null : parent;
    if (all.some((d) => d.parent === parentId && d.name === clean)) return fail(t("deckPicker.nameTaken"));
    const parentLang = all.find((d) => d.id === parentId)?.language ?? "";
    setCreating(true);
    setCreateError(null);
    try {
      const deck = await createDeck({ name: clean, parent: parentId, language: language || parentLang });
      onCreated(deck);
      close();
    } catch (err) {
      const detail = err instanceof ApiError && !err.message.startsWith("Request failed") ? ` (${err.message})` : "";
      fail(t("deckPicker.createFailed") + detail);
    } finally {
      setCreating(false);
    }
  }

  const activeRow = rows.length > 0 ? `${id}-row-${active}` : undefined;
  const listBody = (
    <>
      {searchable && (
        <input
          ref={search}
          className="input deckpick__search"
          type="text"
          role="combobox"
          aria-expanded="true"
          aria-controls={`${id}-list`}
          aria-activedescendant={activeRow}
          aria-autocomplete="list"
          aria-label={t("deckPicker.search")}
          placeholder={t("deckPicker.search")}
          dir="auto"
          autoComplete="off"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          onKeyDown={onListKey}
        />
      )}
      <ul
        ref={list}
        id={`${id}-list`}
        className="deckpick__list"
        role="listbox"
        aria-labelledby={`${id}-label`}
        aria-activedescendant={activeRow}
        tabIndex={0}
        onKeyDown={onListKey}
      >
        {rows.map((d, i) => {
          const on = d ? d.id === value : value === "";
          return (
            <li
              key={d?.id ?? "none"}
              id={`${id}-row-${i}`}
              role="option"
              aria-selected={on}
              className={`deckpick__row ${i === active ? "deckpick__row--active" : ""}`}
              onPointerMove={() => i !== active && setActive(i)}
              onClick={() => pick(d)}
            >
              {d?.language && <span className={`flag flag--${d.language}`}>{d.language}</span>}
              {d ? <DeckLabel deck={d} /> : <span className="deckpick__label">{noneLabel}</span>}
              {d && <span className="deckpick__count">{t("import.deckCount", { count: d.card_count })}</span>}
              <span className="deckpick__check" aria-hidden>{on ? "✓" : ""}</span>
            </li>
          );
        })}
      </ul>
      {rows.length === 0 && (
        <p className="deckpick__none" role="status">
          {t("deckPicker.noMatch")}
        </p>
      )}
    </>
  );
  const listFoot = (
    <button type="button" className="btn btn--ghost deckpick__new" onClick={() => openCreate(rows.length ? "" : query.trim())}>
      {t("deckPicker.new")}
    </button>
  );

  const createBody = (
    <form id={`${id}-form`} className="deckpick__form" onSubmit={onCreate} noValidate>
      <label className="field">
        <span className="field__label">{t("decks.nameLabel")}</span>
        <input
          ref={nameInput}
          className={`input ${createError ? "input--invalid" : ""}`}
          dir="auto"
          maxLength={120}
          autoComplete="off"
          placeholder={t("deckPicker.namePlaceholder")}
          aria-invalid={!!createError}
          aria-describedby={createError ? `${id}-create-error` : undefined}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setCreateError(null);
          }}
        />
      </label>
      {createError && (
        <p id={`${id}-create-error`} className="auth__error" role="alert">{createError}</p>
      )}
      <label className="field">
        <span className="field__label">{t("decks.languageField")}</span>
        <select className="input" value={language} onChange={(e) => setLanguage(e.target.value as "de" | "en" | "")}>
          <option value="">{t(parent === "" ? "decks.noLanguage" : "decks.inheritLanguage")}</option>
          <option value="de">{t("common.german")}</option>
          <option value="en">{t("common.english")}</option>
        </select>
      </label>
      {all.length > 0 && (
        <label className="field">
          <span className="field__label">{t("decks.parentLabel")}</span>
          <select
            className="input"
            value={parent}
            onChange={(e) => {
              setParent(e.target.value ? Number(e.target.value) : "");
              setCreateError(null);
            }}
          >
            <option value="">{t("decks.topLevel")}</option>
            {all.map((d) => (
              <option key={d.id} value={d.id}>{t("decks.under", { name: d.full_name })}</option>
            ))}
          </select>
        </label>
      )}
    </form>
  );
  const createFoot = (
    <>
      <button type="button" className="btn btn--ghost" onClick={() => (options.length ? openList() : close())}>
        {t("common.cancel")}
      </button>
      <button type="submit" form={`${id}-form`} className="btn btn--primary" aria-disabled={creating}>
        {creating ? t("decks.creating") : t("decks.createBtn")}
      </button>
    </>
  );

  const title = view === "create" ? t("decks.newTitle") : label;
  const body = view === "create" ? createBody : listBody;
  const foot = view === "create" ? createFoot : listFoot;
  const describedBy = error ? `${id}-error` : undefined;

  return (
    <div className="deckpick" ref={root}>
      <span className="deckpick__heading" id={`${id}-label`}>{label}</span>

      {loadFailed ? (
        <div className="deckpick__empty deckpick__empty--invalid" role="alert">
          <span>{t("deckPicker.loadFailed")}</span>
          <button type="button" ref={trigger} className="btn btn--ghost" onClick={onRetry}>
            {t("deckPicker.retry")}
          </button>
        </div>
      ) : noDecks && !noneLabel ? (
        <div className={`deckpick__empty ${error ? "deckpick__empty--invalid" : ""}`}>
          <span>
            <strong>{t("decks.noDecks")}</strong>
            <br />
            {t("deckPicker.emptyHint")}
          </span>
          <button
            type="button"
            ref={trigger}
            className="btn btn--primary"
            aria-haspopup="dialog"
            aria-expanded={view !== "closed"}
            aria-describedby={describedBy}
            onClick={() => openCreate()}
          >
            {t("deckPicker.createFirst")}
          </button>
        </div>
      ) : (
        <button
          type="button"
          ref={trigger}
          className={`deckpick__trigger ${selected || noneLabel ? "deckpick__trigger--set" : ""} ${error ? "deckpick__trigger--invalid" : ""}`}
          aria-haspopup="dialog"
          aria-expanded={view !== "closed"}
          aria-labelledby={`${id}-label ${id}-value`}
          aria-describedby={describedBy}
          disabled={decks === null}
          onClick={() => (view === "closed" ? openList() : close())}
        >
          <span className="deckpick__value" id={`${id}-value`}>
            {selected?.language && <span className={`flag flag--${selected.language}`}>{selected.language}</span>}
            {selected ? (
              <DeckLabel deck={selected} />
            ) : (
              <span className="deckpick__label">
                {decks === null ? t("common.loading") : noneLabel ?? t("import.chooseDeck")}
              </span>
            )}
          </span>
          {selected && <span className="deckpick__change">{t("deckPicker.change")}</span>}
          <span className="deckpick__chev" aria-hidden>▾</span>
        </button>
      )}

      {error && !loadFailed && (
        <p className="deckpick__error" id={`${id}-error`} role="alert">{error}</p>
      )}

      {view !== "closed" &&
        (phone ? (
          <Modal title={title} labelledBy={`${id}-title`} onClose={() => close()} footer={foot}>
            {body}
          </Modal>
        ) : (
          <div
            className="deckpick__pop"
            role="dialog"
            aria-labelledby={view === "create" ? `${id}-title` : `${id}-label`}
            ref={pop}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                e.stopPropagation();
                close();
              }
            }}
            onBlur={(e) => {
              // Tabbing past the list closes it, like a native dropdown.
              const to = e.relatedTarget as Node | null;
              if (view === "list" && to && !root.current?.contains(to)) close(false);
            }}
          >
            {view === "create" && <h2 className="deckpick__title" id={`${id}-title`}>{title}</h2>}
            {body}
            <div className="deckpick__foot">{foot}</div>
          </div>
        ))}
    </div>
  );
}
