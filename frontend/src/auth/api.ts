/**
 * Centralised API client. Token state lives in module scope so every
 * request can attach the bearer header and transparently refresh + retry
 * on 401. AuthContext is the only writer via `configureAuth(...)`.
 */
import type { UiLanguage } from "../i18n/languages";
import { apiErrorText, networkErrorText } from "../lib/apiErrors";

export type AuthTokens = { access: string; refresh: string };

type AuthConfig = {
  tokens: AuthTokens | null;
  onTokensChange: ((tokens: AuthTokens) => void) | null;
  onAuthFailed: (() => void) | null;
};

const _state: AuthConfig = {
  tokens: null,
  onTokensChange: null,
  onAuthFailed: null,
};

const API_BASE_URL = ((import.meta as any).env.VITE_API_URL ?? "") as string;

// The backend runs on a free instance that sleeps after inactivity and takes a
// while to wake. Rather than failing the first request with a scary error, we
// retry transparently with backoff and broadcast a "waking" status so the UI
// can show a friendly banner.
const WAKE_RETRY_DELAYS = [1200, 2500, 4000, 5000, 6000, 8000, 8000]; // ~35s total

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function emitWaking(on: boolean) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("nemo:waking", { detail: on }));
  }
}

/** fetch() that rides out a cold start: retries when the network call fails
 * (the proxy 502s before CORS headers, so fetch rejects) or on 502/503/504. */
async function fetchResilient(url: string, init: RequestInit): Promise<Response> {
  const isGet = (init.method ?? "GET").toUpperCase() === "GET";
  let waking = false;
  try {
    for (let attempt = 0; ; attempt++) {
      try {
        const res = await fetch(url, init);
        if (isGet && [502, 503, 504].includes(res.status) && attempt < WAKE_RETRY_DELAYS.length) {
          if (!waking) emitWaking((waking = true));
          await sleep(WAKE_RETRY_DELAYS[attempt]);
          continue;
        }
        return res;
      } catch (err) {
        if (attempt >= WAKE_RETRY_DELAYS.length) throw err;
        if (!waking) emitWaking((waking = true));
        await sleep(WAKE_RETRY_DELAYS[attempt]);
      }
    }
  } finally {
    if (waking) emitWaking(false);
  }
}

export function configureAuth(opts: Partial<AuthConfig>) {
  if (opts.tokens !== undefined) _state.tokens = opts.tokens;
  if (opts.onTokensChange !== undefined) _state.onTokensChange = opts.onTokensChange;
  if (opts.onAuthFailed !== undefined) _state.onAuthFailed = opts.onAuthFailed;
}

export function getAccessToken(): string | null {
  return _state.tokens?.access ?? null;
}

export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
    Object.setPrototypeOf(this, NetworkError.prototype);
  }
}

export class ServerError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ServerError";
    this.status = status;
    Object.setPrototypeOf(this, ServerError.prototype);
  }
}

export class ApiError extends Error {
  status: number;
  /** The server said what was wrong; otherwise `message` is a general one. */
  explained: boolean;
  constructor(message: string, status: number, explained = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.explained = explained;
    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

export async function refreshAccessToken(): Promise<string | null> {
  const refresh = _state.tokens?.refresh;
  if (!refresh) return null;

  let res: Response;
  try {
    res = await fetchResilient(API_BASE_URL + "/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    });
  } catch (err) {
    throw new NetworkError(
      "Network error during token refresh: " +
        (err instanceof Error ? err.message : String(err)),
    );
  }

  if (res.status >= 500) {
    throw new ServerError("Server error during token refresh", res.status);
  }
  if (!res.ok) return null;

  const data = (await res.json().catch(() => ({}))) as { access?: string };
  if (!data.access) return null;

  const newTokens = { access: data.access, refresh };
  _state.tokens = newTokens;
  _state.onTokensChange?.(newTokens);
  return data.access;
}

async function jsonRequest<T>(path: string, init: RequestInit): Promise<T> {
  const buildHeaders = (token: string | null): HeadersInit => ({
    ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers ?? {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  });

  let res: Response;
  try {
    res = await fetchResilient(API_BASE_URL + path, { ...init, headers: buildHeaders(getAccessToken()) });
  } catch (err) {
    console.warn("Request failed:", err);
    throw new NetworkError(networkErrorText());
  }

  if (res.status === 401 && _state.tokens?.refresh && !path.startsWith("/api/auth/")) {
    const fresh = await refreshAccessToken();
    if (fresh) {
      res = await fetchResilient(API_BASE_URL + path, { ...init, headers: buildHeaders(fresh) });
    } else {
      _state.onAuthFailed?.();
    }
  }

  const isNoContent = res.status === 204;
  const body = isNoContent ? ({} as any) : await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401) _state.onAuthFailed?.();
    const detail = (body as { detail?: unknown }).detail;
    const text = apiErrorText(detail, res.status);
    if (res.status >= 500) throw new ServerError(text, res.status);
    throw new ApiError(text, res.status, typeof detail === "string" && !!detail);
  }
  return body as T;
}

// ====== Types ======

export type SubscriptionState = "trial" | "active" | "expired";

export type SubscriptionSummary = {
  state: SubscriptionState;
  is_active: boolean;
  access_until: string | null;
  days_left: number;
  plan: string | null;
  /** The raised-limit tier ("basic"/"pro"), or null. */
  tier: string | null;
  /** AI actions used in the current 1-day window. */
  ai_used: number;
  /** Daily AI limit, or null when unlimited (staff). */
  ai_limit: number | null;
  /** An old subscription request is still open. Not shown in the app. */
  pending: boolean;
};

export type AuthUser = {
  id: number;
  email: string;
  display_name: string;
  /** What the interface is written in (see i18n/languages.ts). */
  ui_language: UiLanguage;
  /** What the user wants to learn, and what they already understand. Distinct
   *  from ui_language, which is only the interface. Drive which reels reach
   *  them — see lib/languages.ts. Empty means "not asked yet". */
  learning_languages: string[];
  known_languages: string[];
  date_joined: string;
  /** Feature flags this user holds (see lib/features.ts). */
  feature_flags: string[];
  /** AI usage and limit for the app chrome. */
  subscription: SubscriptionSummary;
  /** Has the welcome flow been completed? False routes into /welcome. */
  onboarded: boolean;
  /** Asked how much they want to study a day? False asks once — see
   * components/DailyLimitsPrompt.tsx. */
  daily_limits_asked: boolean;
  /** Django admin access — gates the "enable support alerts" push opt-in. */
  is_staff: boolean;
  /** May open the user activity page; only the accounts named on the server. */
  can_view_user_activity: boolean;
  /** This user's own invite code — the `?ref=` value in links they share. */
  referral_code: string;
  /** Daily "time to study" reminder, "HH:MM:SS" — null means off. */
  study_reminder_time: string | null;
  /** IANA timezone the reminder time is interpreted in (auto-set from the browser). */
  study_reminder_timezone: string;
  /** Which channel delivers the reminder — mutually exclusive. */
  study_reminder_channel: "push" | "telegram";
  /** Has the Telegram "Connect" handshake completed (a linked chat_id)? Read-only. */
  telegram_connected: boolean;
  /** Agreed to usage analytics? null means not asked yet — see lib/consent.ts. */
  analytics_consent: boolean | null;
};

export type RequestOtpResponse = {
  otp_id: string;
  expires_at: string;
  emailed?: boolean;
  dev_code?: string;
};

export type VerifyOtpResponse = AuthTokens & {
  user: AuthUser;
  is_new_user: boolean;
  /** The invite reward (a month of Basic) was granted to this new account. */
  referral_applied: boolean;
};

/** What the card teaches — mostly a part of speech. "vocab" is the catch-all
 * for a word whose role has no type of its own (nouns above all); "sentence"
 * and "grammar" are the two non-word formats. Mirrors backend CardType. */
export type CardType =
  | "vocab"
  | "sentence"
  | "grammar"
  | "verb"
  | "adjective"
  | "adverb"
  | "preposition"
  /** One German verb's Perfekt form: front "kaufen" + a "Perfekt?" cue,
   * back "habe … gekauft". */
  | "perfekt"
  /** A German sentence drilling the word order its connector forces
   * ("Ich bin müde. Deshalb gehe ich …"); structure in `word_order`. */
  | "connector";
export type Article = "none" | "der" | "die" | "das" | "plural";

/** One row of a verb card's conjugation table: a tense/situation, the
 * conjugated form in the card's language, and its meaning. */
export type Conjugation = { tense: string; form: string; meaning: string };
/** A grammar hint written in parentheses after an imported item —
 * "Ich komme zu dir. (zu + Person)" — with a one-line explanation. */
export type GrammarHint = { pattern: string; explanation: string };
/** Which word order a German connector forces: "pos0" (aber/denn/und/oder —
 * before the clause, order unchanged), "pos1" (deshalb/sonst/dann — takes
 * Position 1, verb before subject) or "sub" (weil/wenn/dass — verb last). */
export type WordOrderGroup = "pos0" | "pos1" | "sub";
/** A connector card's structure: the two clauses (plain standalone
 * sentences) the front asks to join with `join`, plus the connector and the
 * verb whose position it controls in the full sentence (the card's front). */
export type WordOrder = {
  group: WordOrderGroup;
  connector: string;
  verb: string;
  clause1: string;
  clause2: string;
  join: string;
};
export type CardState = "new" | "learning" | "review" | "relearning" | "suspended";

export type GrammarTable = {
  headers: string[];
  rows: string[][];
  highlight?: [number, number];
  /** "forms": a grouped grammar card, see FormsTable. */
  kind?: "forms";
  genders?: NounGender[][];
};

/** Several forms of one rule on a single card. Each row is
 * [form, meaning, note]; `genders` holds the nouns of each row. */
export type FormsTable = GrammarTable & { kind: "forms" };

/**
 * A noun's analysis for a German sentence: its true gender (for colouring)
 * plus the article as used, its grammatical case, and why — for the case table.
 */
export type NounGender = {
  noun: string;
  gender: "der" | "die" | "das" | "plural";
  article?: string;
  case?: string; // Nominativ | Akkusativ | Dativ | Genitiv
  reason?: string;
  trigger?: string; // the word that forces the case (preposition/verb)
};

/** `new` / `due` are what today's limits still allow; `unseen` is every card in
 * the subtree that has never been started, limits aside. */
export type DeckCounts = {
  new: number;
  learning: number;
  due: number;
  total: number;
  unseen: number;
};

/** The daily study limits of one language, for all the user's decks together.
 * `reviews_per_day` is the whole daily round, new cards included;
 * `new_min_per_day` of its slots are kept for new cards; `new_per_day` caps new
 * cards per day. */
export type StudyLimits = { reviews_per_day: number; new_min_per_day: number; new_per_day: number };

/** The two of them we ask about; Settings has all three. */
export type DailyLimits = Pick<StudyLimits, "new_per_day" | "reviews_per_day">;

export const REVIEWS_PER_DAY_CHOICES = [25, 50, 75, 100, 150, 200, 250, 350, 500] as const;
export const MAX_NEW_PER_DAY = 500;

export type Deck = {
  id: number;
  name: string;
  full_name: string;
  parent: number | null;
  language: "de" | "en" | "";
  color: string;
  config: number;
  counts: DeckCounts;
  /** True when the current user owns this deck (always true outside the
   * "shared with me" list). */
  is_owner: boolean;
  /** Joined through a share link: mine to study, not to change. */
  view_only: boolean;
  /** A view-only deck whose owner deleted the original; it stays as it is. */
  orphaned: boolean;
  /** Empty on a view-only deck. */
  owner_email: string;
  /** Emails this deck has been shared with — only populated for the owner. */
  shared_with: string[];
  /** Total (forward) cards in this deck + its subtree. */
  card_count: number;
  /** The daily limits of the language this deck's new cards are in. */
  limits: StudyLimits & { language: string };
  /** When a study session was last opened on this deck itself (not on a
   * parent or child of it); null if never. Home's "continue" list. */
  last_studied_at: string | null;
  /** Listed on Home's "continue" list. The system bookmarks decks the user
   * studies; setting it via updateDeck is the user's own choice and sticks
   * (false = "don't put this back"). */
  bookmarked: boolean;
  created_at: string;
};

export type CardImage = { id: number; url: string };

export type Card = {
  id: number;
  deck: number;
  deck_name?: string;
  deck_language?: string;
  /** From a deck joined through a share link: can be reviewed, not edited. */
  view_only?: boolean;
  card_type: CardType;
  direction: "forward" | "reverse";
  /** Set on a reverse card: the forward card it mirrors. */
  reverse_of?: number | null;
  has_reverse?: boolean;
  images?: CardImage[];
  language: string;
  front: string;
  back: string;
  reading: string;
  article: Article;
  plural: string;
  example: string;
  notes: string;
  /** AI-generated memory aid ("🧠" button) — cached, "" until generated. */
  mnemonic: string;
  table: GrammarTable | null;
  genders: NounGender[];
  conjugations: Conjugation[];
  tags: string[];
  /** Same-language synonyms of the front term ("anfangen = beginnen"). */
  synonyms: string[];
  /** "(zu + Person)"-style grammar hints, shown on the back. */
  grammar_hints?: GrammarHint[];
  /** Connector cards only ({} otherwise). */
  word_order?: WordOrder | Record<string, never>;
  state: CardState;
  due: string;
  interval_days: number;
  ease: number;
  reps: number;
  lapses: number;
  is_leech: boolean;
  intervals?: Record<string, string> | null;
  created_at: string;
  updated_at: string;
};

/** A draft card straight out of the importer (no scheduling fields yet). */
export type DraftCard = {
  card_type: CardType;
  language: string;
  front: string;
  back: string;
  reading: string;
  article: Article;
  plural: string;
  example: string;
  notes: string;
  table: GrammarTable | null;
  genders: NounGender[];
  conjugations: Conjugation[];
  tags: string[];
  synonyms: string[];
  grammar_hints?: GrammarHint[];
  word_order?: WordOrder | Record<string, never>;
};

// ====== Auth ======

export function requestOtp(email: string): Promise<RequestOtpResponse> {
  return jsonRequest<RequestOtpResponse>("/api/auth/request-otp", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function verifyOtp(
  otpId: string,
  code: string,
  referralCode?: string | null,
  analyticsConsent?: boolean | null,
  /** What this device shows. A new account starts in it; an existing one keeps its own. */
  uiLanguage?: UiLanguage,
): Promise<VerifyOtpResponse> {
  return jsonRequest<VerifyOtpResponse>("/api/auth/verify-otp", {
    method: "POST",
    body: JSON.stringify({
      otp_id: otpId,
      code,
      ...(referralCode ? { referral_code: referralCode } : {}),
      ...(analyticsConsent != null ? { analytics_consent: analyticsConsent } : {}),
      ...(uiLanguage ? { ui_language: uiLanguage } : {}),
    }),
  });
}

export function fetchMe(): Promise<AuthUser> {
  return jsonRequest<AuthUser>("/api/me", { method: "GET" });
}

export function updateMe(
  payload: Partial<
    Pick<
      AuthUser,
      | "display_name"
      | "ui_language"
      | "learning_languages"
      | "known_languages"
      | "daily_limits_asked"
      | "onboarded"
      | "study_reminder_time"
      | "study_reminder_timezone"
      | "study_reminder_channel"
      | "analytics_consent"
    >
  >,
): Promise<AuthUser> {
  return jsonRequest<AuthUser>("/api/me", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

// ====== AI limit ======

/** Today's AI usage and limit, and how long a raised limit lasts. */
export function fetchSubscription(): Promise<SubscriptionSummary> {
  return jsonRequest<SubscriptionSummary>("/api/subscription", { method: "GET" });
}

// ====== Decks ======

export function fetchDecks(): Promise<Deck[]> {
  return jsonRequest<Deck[]>("/api/decks/", { method: "GET" });
}

/** The decks cards can go into: every one but those joined through a link. */
export function fetchEditableDecks(): Promise<Deck[]> {
  return fetchDecks().then((decks) => decks.filter((d) => !d.view_only));
}

export function createDeck(payload: {
  name: string;
  parent?: number | null;
  language?: "de" | "en" | "";
}): Promise<Deck> {
  return jsonRequest<Deck>("/api/decks/", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((deck) => {
    return deck;
  });
}

export function updateDeck(
  id: number,
  payload: Partial<{
    name: string;
    parent: number | null;
    language: "de" | "en" | "";
    bookmarked: boolean;
  }>,
): Promise<Deck> {
  return jsonRequest<Deck>(`/api/decks/${id}/`, { method: "PATCH", body: JSON.stringify(payload) });
}

/** One language the user studies ("none": cards without a language). `today` is
 * what is left to study now in all their decks together. */
export type LanguageLimitRow = {
  language: string;
  card_count: number;
  limits: StudyLimits;
  today: { new: number; due: number };
};

export function fetchLanguageLimits(): Promise<LanguageLimitRow[]> {
  // While a release goes out, the backend can be a few minutes behind and leave
  // these out; such rows would break the pages that show them.
  return jsonRequest<LanguageLimitRow[]>("/api/language-limits/", { method: "GET" }).then((rows) =>
    rows.filter((r) => r.limits && r.today),
  );
}

/** Limits left out stay as they are. */
export function updateLanguageLimits(
  language: string,
  limits: Partial<StudyLimits>,
): Promise<{ language: string; limits: StudyLimits }> {
  return jsonRequest(`/api/language-limits/${encodeURIComponent(language)}/`, {
    method: "PUT",
    body: JSON.stringify(limits),
  });
}

export function deleteDeck(id: number): Promise<void> {
  return jsonRequest<void>(`/api/decks/${id}/`, { method: "DELETE" });
}

/** Provision the Menschen + Oxford starter deck trees for the current user.
 * Idempotent — safe to call whether or not they already exist. Triggered by
 * finishing (or skipping) the placement test rather than at signup, so a
 * brand-new account stays empty until the user actually engages with it. */
export function seedStarterDecks(): Promise<{ decks: number }> {
  return jsonRequest("/api/decks/seed/", { method: "POST" });
}

/** Decks another user has shared with me — see shareDeck/importDeck. */
export function fetchSharedDecks(): Promise<Deck[]> {
  return jsonRequest<Deck[]>("/api/decks/shared/", { method: "GET" });
}

/** Share a deck (owner only) with another registered user by email. Grants
 * them an Import button, not live access — see importDeck. */
export function shareDeck(id: number, email: string): Promise<Deck> {
  return jsonRequest<Deck>(`/api/decks/${id}/shares/`, {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function unshareDeck(id: number, email: string): Promise<Deck> {
  return jsonRequest<Deck>(`/api/decks/${id}/shares/`, {
    method: "DELETE",
    body: JSON.stringify({ email }),
  });
}

/** Copy a shared deck's whole subtree (decks + cards + images) into my own
 * account, nested under a "Shared by {owner}" deck, with fresh SRS state. */
export function importDeck(id: number): Promise<{ deck: number }> {
  return jsonRequest(`/api/decks/${id}/import/`, { method: "POST" });
}

/** Something's share link and who joined through it, as only its owner sees it. */
export type ShareLinkState = {
  /** null while there is no working link. */
  token: string | null;
  turned_off: boolean;
  people: { name: string; email: string; transcript?: boolean }[];
  /** Podcast folders only: the link that also gives the episodes' text. */
  transcript_token?: string | null;
};

/** GET shows the link, POST makes it (or a new one, after turning it off), DELETE turns it off. */
export type ShareLinkMethod = "GET" | "POST" | "DELETE";

export function deckLink(id: number, method: ShareLinkMethod): Promise<ShareLinkState> {
  return jsonRequest<ShareLinkState>(`/api/decks/${id}/link/`, { method });
}

export type SharedDeckPreview = {
  name: string;
  language: string;
  card_count: number;
  subdeck_count: number;
};

/** What a link leads to. No account needed; 404 = no such link, 410 = turned off. */
export function fetchSharedDeck(token: string): Promise<SharedDeckPreview> {
  return jsonRequest<SharedDeckPreview>(`/api/shared-decks/${encodeURIComponent(token)}/`, { method: "GET" });
}

/** Add the link's deck to my decks, view-only. Safe to repeat. */
export function joinSharedDeck(token: string): Promise<{ deck: number; is_owner: boolean; created: boolean }> {
  return jsonRequest(`/api/shared-decks/${encodeURIComponent(token)}/join/`, { method: "POST" });
}

// ====== Cards ======

export type Paginated<T> = {
  results: T[];
  count: number;
  page: number;
  page_size: number;
  num_pages: number;
};

/** A page of a deck's cards, optionally filtered by a search term / type. */
export function fetchCards(
  deckId: number,
  opts?: { page?: number; pageSize?: number; q?: string; type?: CardType },
): Promise<Paginated<Card>> {
  const p = new URLSearchParams({ deck: String(deckId) });
  if (opts?.page) p.set("page", String(opts.page));
  if (opts?.pageSize) p.set("page_size", String(opts.pageSize));
  if (opts?.q) p.set("q", opts.q);
  if (opts?.type) p.set("type", opts.type);
  return jsonRequest<Paginated<Card>>(`/api/cards/?${p.toString()}`, { method: "GET" });
}

export function createCard(payload: Partial<Card> & { deck: number; front: string }): Promise<Card> {
  return jsonRequest<Card>("/api/cards/", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((card) => {
    return card;
  });
}

export function updateCard(id: number, payload: Partial<Card>): Promise<Card> {
  return jsonRequest<Card>(`/api/cards/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteCard(id: number): Promise<void> {
  return jsonRequest<void>(`/api/cards/${id}/`, { method: "DELETE" });
}

/** Colour a single card (article for vocab, noun genders for sentence/grammar). */
export function colourizeCard(id: number): Promise<Card> {
  return jsonRequest<Card>(`/api/cards/${id}/colourize/`, { method: "POST" });
}

/** Generate (or, if already cached, just re-fetch) an AI memory aid for a
 * card — free on repeat calls once generated, since the backend caches it. */
export function generateMnemonic(id: number): Promise<Card> {
  return jsonRequest<Card>(`/api/cards/${id}/mnemonic/`, { method: "POST" });
}

/** Fetch one card (with grade-interval previews) to study it on its own. */
export function fetchCardForReview(id: number): Promise<Card> {
  return jsonRequest<Card>(`/api/cards/${id}/review/`, { method: "GET" });
}

/** Auto-find a small image for a card and attach it. */
export function findCardImage(cardId: number): Promise<CardImage> {
  return jsonRequest<CardImage>(`/api/cards/${cardId}/find-image/`, { method: "POST" });
}

export function addCardImage(cardId: number, file: File): Promise<CardImage> {
  const fd = new FormData();
  fd.append("image", file);
  return jsonRequest<CardImage>(`/api/cards/${cardId}/images/`, { method: "POST", body: fd });
}

export function deleteCardImage(cardId: number, imageId: number): Promise<void> {
  return jsonRequest<void>(`/api/cards/${cardId}/images/${imageId}/`, { method: "DELETE" });
}

/** What a deck's cards look like — for the import page's target-deck picker. */
export type DeckProfile = {
  id: number;
  language: "de" | "en" | "";
  /** The deck's language, else the most common language of its cards. */
  front_language: "de" | "en" | "";
  /** Inferred from the script of existing card backs; "" for an empty deck. */
  back_language: string;
  card_count: number;
  samples: { front: string; back: string; synonyms: string[]; article: Article; card_type: CardType }[];
};

export function fetchDeckProfile(id: number): Promise<DeckProfile> {
  return jsonRequest<DeckProfile>(`/api/decks/${id}/profile/`, { method: "GET" });
}

export interface BulkCreateResult {
  created: number;
  /** Already in the deck: not added again, their review starts over instead. */
  repeated?: number;
  deck: number;
}

export function bulkCreateCards(deck: number, cards: DraftCard[]): Promise<BulkCreateResult> {
  return jsonRequest<BulkCreateResult>("/api/cards/bulk/", {
    method: "POST",
    body: JSON.stringify({ deck, cards }),
  }).then((res) => {
    return res;
  });
}

// ====== Study ======

export function fetchStudyQueue(deckId: number): Promise<Card[]> {
  return jsonRequest<Card[]>(`/api/decks/${deckId}/study/`, { method: "GET" });
}

export function answerCard(cardId: number, rating: 1 | 2 | 3 | 4, timeMs = 0): Promise<Card> {
  return jsonRequest<Card>(`/api/cards/${cardId}/answer/`, {
    method: "POST",
    body: JSON.stringify({ rating, time_ms: timeMs }),
  });
}

export function undoLastAnswer(): Promise<Card> {
  return jsonRequest<Card>("/api/cards/undo/", { method: "POST" });
}

// ====== Custom review ======
// An extra pass over a filtered set of a deck's cards. Answers are logged
// apart from the normal routine: no card's schedule changes, and the daily
// limits, streak and stats don't count them (backend apps/cards/custom_review.py).

export type CustomReviewFilters = {
  /** Card types, plus "noun" (a vocab card with a German article). [] = all. */
  types: string[];
  /** new / learning / review / suspended. [] = everything but suspended. */
  states: string[];
  /** Only review cards whose next review is at least this many days away. */
  dueAfter: number | null;
  /** Only cards forgotten at least once. */
  lapsed: boolean;
  direction: "" | "forward" | "reverse";
  order: "random" | "deck" | "hardest";
  /** null = every matching card (the server caps it at 500). */
  limit: number | null;
};

function customReviewQuery(f: CustomReviewFilters, extra: Record<string, string> = {}): string {
  const p = new URLSearchParams(extra);
  if (f.types.length) p.set("types", f.types.join(","));
  if (f.states.length) p.set("states", f.states.join(","));
  if (f.dueAfter != null) p.set("due_after", String(f.dueAfter));
  if (f.lapsed) p.set("lapsed", "1");
  if (f.direction) p.set("direction", f.direction);
  p.set("order", f.order);
  if (f.limit != null) p.set("limit", String(f.limit));
  return p.toString();
}

export function countCustomReview(deckId: number, f: CustomReviewFilters): Promise<{ total: number }> {
  return jsonRequest(`/api/decks/${deckId}/custom-review/?${customReviewQuery(f, { count: "1" })}`, {
    method: "GET",
  });
}

// ---- Saved rounds: a started custom review is kept on the server so it can be
// left (app closed, another page) and resumed, and stays as history after.

export type CustomReviewSummary = {
  id: number;
  deck: number;
  deck_name: string;
  /** The filters it was started with, as the server normalised them. */
  filters: {
    types?: string[];
    states?: string[];
    due_after?: number | null;
    lapsed?: boolean;
    direction?: string;
    order?: string;
    limit?: number;
  };
  total: number;
  remaining: number;
  /** Distinct cards answered at least once. */
  answered: number;
  /** Of those, known on the first try / missed ("Again") on the first try. */
  knew: number;
  missed: number;
  answers: number;
  retry_of: number | null;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
};

export type CustomReviewDetail = CustomReviewSummary & {
  /** Card ids still to go, front first (an id repeats after an "Again"). */
  queue: number[];
  cards: Card[];
};

export function startCustomReview(deckId: number, f: CustomReviewFilters): Promise<CustomReviewDetail> {
  return jsonRequest(`/api/decks/${deckId}/custom-review/`, {
    method: "POST",
    body: JSON.stringify({
      types: f.types,
      states: f.states,
      due_after: f.dueAfter,
      lapsed: f.lapsed,
      direction: f.direction,
      order: f.order,
      ...(f.limit != null ? { limit: f.limit } : {}),
    }),
  });
}

export function fetchCustomReviews(
  opts: { status?: "active" | "finished"; deck?: number; limit?: number } = {},
): Promise<CustomReviewSummary[]> {
  const p = new URLSearchParams();
  if (opts.status) p.set("status", opts.status);
  if (opts.deck) p.set("deck", String(opts.deck));
  if (opts.limit) p.set("limit", String(opts.limit));
  return jsonRequest(`/api/custom-reviews/?${p}`, { method: "GET" });
}

export function fetchCustomReviewSession(id: number): Promise<CustomReviewDetail> {
  return jsonRequest(`/api/custom-reviews/${id}/`, { method: "GET" });
}

export function answerCustomSession(
  id: number,
  cardId: number,
  rating: 1 | 2 | 3 | 4,
  timeMs = 0,
): Promise<CustomReviewSummary> {
  return jsonRequest(`/api/custom-reviews/${id}/answer/`, {
    method: "POST",
    body: JSON.stringify({ card: cardId, rating, time_ms: timeMs }),
  });
}

export function undoCustomSession(id: number): Promise<CustomReviewSummary & { card: number }> {
  return jsonRequest(`/api/custom-reviews/${id}/undo/`, { method: "POST" });
}

export function retryCustomSession(id: number): Promise<CustomReviewDetail> {
  return jsonRequest(`/api/custom-reviews/${id}/retry/`, { method: "POST" });
}

export async function deleteCustomSession(id: number): Promise<void> {
  await jsonRequest(`/api/custom-reviews/${id}/`, { method: "DELETE" });
}

// ====== Activity / stats ======

export type ActivityDay = { date: string; count: number; seconds: number };
export type ReviewActivity = {
  days: ActivityDay[];
  streak: number;
  longest_streak: number;
  /** Missed days a streak freeze bridged (one missed day keeps the streak;
   * two in a row reset it), newest first, as YYYY-MM-DD. */
  frozen_days?: string[];
  active_days: number;
  today: { count: number; seconds: number };
  total_reviews: number;
  /** Custom reviews — extra practice kept out of the streak and the counts above. */
  custom?: { today: number; today_seconds: number; total: number };
};

export function fetchActivity(): Promise<ReviewActivity> {
  return jsonRequest<ReviewActivity>("/api/stats/activity/", { method: "GET" });
}

/** Ranges the user activity page offers; mirrors accounts/user_activity.py. */
export type UserActivityRange = 7 | 10 | 14 | 30;

export type UserActivityRow = {
  id: number;
  email: string;
  display_name: string;
  date_joined: string;
  /** Lines up with UserActivityReport.days. `active` can be true with no
   * reviews: AI practice, reels and placement tests count too. */
  days: { active: boolean; reviews: number }[];
  active_days: number;
  reviews: number;
  streak: number;
  /** Null when there was nothing in the last four months. */
  last_active: string | null;
};

export type UserActivityReport = {
  /** Oldest first; the last one is today (UTC). */
  days: { date: string; active_users: number }[];
  total_users: number;
  active_users: number;
  /** Most active first. */
  users: UserActivityRow[];
};

/** Refused unless `can_view_user_activity`. */
export function fetchUserActivity(days: UserActivityRange): Promise<UserActivityReport> {
  return jsonRequest<UserActivityReport>(`/api/user-activity/?days=${days}`, { method: "GET" });
}

/** Ranges the performance page offers; the backend rejects anything else. */
export type StatsRange = 7 | 30 | 90 | 365;

/** One day of the review-log series. `new`/`learning`/`review` split `count` by
 * how far along the card was when answered. */
export type StatsDay = {
  date: string;
  count: number;
  seconds: number;
  new: number;
  learning: number;
  review: number;
};

export type StatsHour = { hour: number; count: number; retention: number | null };

export type StatsRatings = { again: number; hard: number; good: number; easy: number };

export type StatsCollection = {
  total: number;
  new: number;
  learning: number;
  young: number;
  mature: number;
  suspended: number;
  due_now: number;
  leeches: number;
  avg_ease: number | null;
  avg_interval: number | null;
};

export type StatsForecastDay = { date: string; count: number; cumulative: number };

export type StatsDeckRow = {
  id: number;
  name: string;
  full_name: string;
  language: string;
  cards: number;
  new: number;
  mature: number;
  due: number;
  reviews: number;
  seconds: number;
  retention: number | null;
};

export type StatsLeech = {
  id: number;
  front: string;
  back: string;
  deck: string;
  lapses: number;
  state: CardState;
  interval_days: number;
  is_leech: boolean;
};

export type StatsOverview = {
  range_days: StatsRange;
  range: {
    reviews: number;
    seconds: number;
    active_days: number;
    avg_per_active_day: number;
    avg_seconds_per_card: number;
    /** True retention (0–1) over review-state answers, or null with none yet. */
    retention: number | null;
    mature_answers: number;
    ratings: StatsRatings;
    days: StatsDay[];
    hours: StatsHour[];
  };
  collection: StatsCollection;
  forecast: StatsForecastDay[];
  intervals: { label: string; count: number }[];
  decks: StatsDeckRow[];
  leeches: StatsLeech[];
};

/** Everything the performance page renders, for the given trailing window. */
export function fetchStatsOverview(days: StatsRange): Promise<StatsOverview> {
  return jsonRequest<StatsOverview>(`/api/stats/overview/?days=${days}`, { method: "GET" });
}

// ====== Import ======

export function parseImport(payload: {
  text: string;
  language?: "de" | "en" | "";
  /** Language the card backs should be written in (the target deck's). */
  back_language?: string;
}): Promise<{ cards: DraftCard[]; source: string }> {
  return jsonRequest("/api/import/parse/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export type EnrichResult = {
  /** The part of speech detected from the text — may differ from the card_type
   * sent in the request, which is only a hint. */
  card_type?: CardType;
  back: string;
  reading: string;
  article: Article;
  plural: string;
  example: string;
  /** Perfekt cards only: the verb's meaning. */
  notes?: string;
  /** Set when the front carried "(…)" hints or hint_patterns were sent: the
   * front without them, and each hint with its explanation. */
  front?: string;
  grammar_hints?: GrammarHint[];
};

/** Translate one term + fill reading/article/example (the Translate button). */
export function enrichCard(payload: {
  front: string;
  language?: "de" | "en" | "";
  card_type?: CardType;
  back_language?: string;
  /** Hint patterns on the card that still need an explanation. */
  hint_patterns?: string[];
}): Promise<EnrichResult> {
  return jsonRequest<EnrichResult>("/api/import/enrich/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export type ConjugateResult = { back: string; conjugations: Conjugation[] };

/** Conjugate a verb across the tenses a learner needs (the Fill button). */
export function conjugateVerb(payload: {
  front: string;
  language?: "de" | "en" | "";
  back_language?: string;
}): Promise<ConjugateResult> {
  return jsonRequest<ConjugateResult>("/api/import/conjugate/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export type AnkiImportResult = {
  decks: number;
  notes: number;
  cards: number;
  reversed: number;
  /** Notes the deck already had: skipped, their progress untouched. */
  repeated?: number;
  truncated: boolean;
  max_notes: number;
};

/** Import an Anki .apkg/.colpkg export: rebuild decks + create cards. */
export function importAnki(file: File, parentDeck: number | null): Promise<AnkiImportResult> {
  const fd = new FormData();
  fd.append("file", file);
  if (parentDeck != null) fd.append("parent_deck", String(parentDeck));
  return jsonRequest<AnkiImportResult>("/api/import/anki/", { method: "POST", body: fd });
}

// ====== Books ======

export type BookLesson = {
  id: number;
  title: string;
  position: number;
  card_count: number;
  processed: boolean;
  published: boolean;
  page_start: number | null;
  page_end: number | null;
  pdf_url: string | null;
};

export type BookLessonDetail = BookLesson & { raw_text: string; cards: DraftCard[] };

export type Book = {
  id: number;
  title: string;
  source_language: "de" | "en" | "";
  translation_language: string;
  status: "processing" | "ready" | "failed";
  color: string;
  note: string;
  lessons: BookLesson[];
  lesson_count: number;
  card_count: number;
  has_pdf: boolean;
  is_owner: boolean;
  owner_email: string;
  shared_with: string[];
  created_at: string;
};

export type PageMapItem = { num: number; start_page: number };

export function fetchBooks(): Promise<Book[]> {
  return jsonRequest<Book[]>("/api/books/", { method: "GET" });
}

export function fetchSharedBooks(): Promise<Book[]> {
  return jsonRequest<Book[]>("/api/books/shared/", { method: "GET" });
}

export function fetchBook(id: number): Promise<Book> {
  return jsonRequest<Book>(`/api/books/${id}/`, { method: "GET" });
}

export function shareBook(id: number, email: string): Promise<Book> {
  return jsonRequest<Book>(`/api/books/${id}/shares/`, {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function unshareBook(id: number, email: string): Promise<Book> {
  return jsonRequest<Book>(`/api/books/${id}/shares/`, {
    method: "DELETE",
    body: JSON.stringify({ email }),
  });
}

/** Per-page scan of a PDF → editable unit→start-page map (saves nothing). */
export function analyzeBook(payload: {
  file: File;
  lesson_label?: string;
  from_lesson: number;
  to_lesson: number;
  pages_per_unit?: number | null;
}): Promise<{ page_count: number; detected_count: number; units: PageMapItem[] }> {
  const fd = new FormData();
  fd.append("file", payload.file);
  if (payload.lesson_label) fd.append("lesson_label", payload.lesson_label);
  fd.append("from_lesson", String(payload.from_lesson));
  fd.append("to_lesson", String(payload.to_lesson));
  if (payload.pages_per_unit != null) fd.append("pages_per_unit", String(payload.pages_per_unit));
  return jsonRequest("/api/books/analyze/", { method: "POST", body: fd });
}

export function uploadBook(payload: {
  title: string;
  source_language: "de" | "en" | "";
  translation_language: string;
  text?: string;
  file?: File | null;
  lesson_label?: string;
  from_lesson?: number | null;
  to_lesson?: number | null;
  pages_per_unit?: number | null;
  start_page?: number | null;
  page_map?: PageMapItem[] | null;
}): Promise<Book> {
  const fd = new FormData();
  fd.append("title", payload.title);
  fd.append("source_language", payload.source_language);
  fd.append("translation_language", payload.translation_language);
  if (payload.text) fd.append("text", payload.text);
  if (payload.file) fd.append("file", payload.file);
  if (payload.lesson_label) fd.append("lesson_label", payload.lesson_label);
  if (payload.from_lesson != null) fd.append("from_lesson", String(payload.from_lesson));
  if (payload.to_lesson != null) fd.append("to_lesson", String(payload.to_lesson));
  if (payload.pages_per_unit != null) fd.append("pages_per_unit", String(payload.pages_per_unit));
  if (payload.start_page != null) fd.append("start_page", String(payload.start_page));
  if (payload.page_map) fd.append("page_map", JSON.stringify(payload.page_map));
  return jsonRequest<Book>("/api/books/", { method: "POST", body: fd });
}

export function deleteBook(id: number): Promise<void> {
  return jsonRequest<void>(`/api/books/${id}/`, { method: "DELETE" });
}

/** Edit a book's language / translation / title. */
export function updateBook(
  id: number,
  payload: Partial<{ source_language: "de" | "en" | ""; translation_language: string; title: string }>,
): Promise<Book> {
  return jsonRequest<Book>(`/api/books/${id}/`, { method: "PATCH", body: JSON.stringify(payload) });
}

/** Re-split the book's stored PDF with new page settings. Replaces only the
 * lessons whose unit number falls in [from_lesson..to_lesson]; every other
 * lesson is kept, so a book can be re-split range-by-range. */
export function regenerateBook(
  bookId: number,
  payload: {
    from_lesson: number;
    to_lesson: number;
    pages_per_unit?: number | null;
    start_page?: number | null;
    lesson_label?: string;
  },
): Promise<Book> {
  return jsonRequest<Book>(`/api/books/${bookId}/regenerate/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** A lesson's content — the page text assigned to it, plus any cards. */
export function fetchBookLesson(bookId: number, lessonId: number): Promise<BookLessonDetail> {
  return jsonRequest<BookLessonDetail>(`/api/books/${bookId}/lessons/${lessonId}/`, { method: "GET" });
}

/** Extract one lesson's vocabulary (the per-lesson Process button). */
export function processBookLesson(bookId: number, lessonId: number): Promise<BookLesson> {
  return jsonRequest<BookLesson>(`/api/books/${bookId}/lessons/${lessonId}/process/`, {
    method: "POST",
  });
}

export function importBookLesson(
  bookId: number,
  lessonId: number,
  parentDeck: number | null,
): Promise<{ book_deck: number; lesson_deck: number; cards: number }> {
  return jsonRequest(`/api/books/${bookId}/lessons/${lessonId}/import/`, {
    method: "POST",
    body: JSON.stringify({ parent_deck: parentDeck }),
  });
}

/** Publish/unpublish one processed unit to the public deck library. */
export function publishBookLesson(
  bookId: number,
  lessonId: number,
  published: boolean,
): Promise<BookLesson> {
  return jsonRequest<BookLesson>(`/api/books/${bookId}/lessons/${lessonId}/publish/`, {
    method: "POST",
    body: JSON.stringify({ published }),
  });
}

/* ---- Deck library — published book units anyone can copy into their decks. */

export type LibraryBook = {
  id: number;
  title: string;
  source_language: "de" | "en" | "";
  translation_language: string;
  color: string;
  deck_count: number;
  card_count: number;
};

export type LibraryLesson = { id: number; title: string; position: number; card_count: number };

export type LibraryBookDetail = LibraryBook & { lessons: LibraryLesson[] };

export function fetchLibrary(): Promise<LibraryBook[]> {
  return jsonRequest<LibraryBook[]>("/api/library/", { method: "GET" });
}

export function fetchLibraryBook(bookId: number): Promise<LibraryBookDetail> {
  return jsonRequest<LibraryBookDetail>(`/api/library/${bookId}/`, { method: "GET" });
}

/** Copy one published unit (or, with no lesson, the whole book) into the
 * caller's own decks. Free — no AI quota involved. */
export function addLibraryDeck(
  bookId: number,
  lessonId?: number,
): Promise<{ book_deck: number; lesson_deck: number | null; cards: number }> {
  return jsonRequest(`/api/library/${bookId}/add/`, {
    method: "POST",
    body: JSON.stringify(lessonId ? { lesson: lessonId } : {}),
  });
}

/** Get each noun's true gender for a German sentence (Colour-genders button). */
export function analyzeGerman(text: string): Promise<{ nouns: NounGender[]; source: string }> {
  return jsonRequest("/api/import/analyze-de/", {
    method: "POST",
    body: JSON.stringify({ text }),
  });
}

// ====== Writing practice ======

export type WritingIssue = {
  original: string;
  correction: string;
  type: string;
  explanation: string;
};

export type WritingPrompt = {
  text: string;
  source: "books" | "auto";
  book_title?: string;
  lesson_title?: string;
};

export type WritingBook = { id: number; title: string };

export function writingBooks(): Promise<WritingBook[]> {
  return jsonRequest("/api/writing/books/", { method: "GET" });
}

export function writingPrompt(payload: {
  language: string;
  translation_language: string;
  source: "books" | "auto";
  book_id?: number;
}): Promise<WritingPrompt> {
  return jsonRequest("/api/writing/prompt/", { method: "POST", body: JSON.stringify(payload) });
}

export function writingTopic(language: string): Promise<{ topic: string; en: string }> {
  return jsonRequest("/api/writing/topic/", { method: "POST", body: JSON.stringify({ language }) });
}

export function writingCheck(
  text: string,
  language: string,
): Promise<{ feedback: string; issues: WritingIssue[] }> {
  return jsonRequest("/api/writing/check/", { method: "POST", body: JSON.stringify({ text, language }) });
}

export function writingToCard(payload: {
  language: string;
  front: string;
  back?: string;
  notes?: string;
}): Promise<{ card_id: number; deck_id: number; deck_name: string }> {
  return jsonRequest("/api/writing/card/", { method: "POST", body: JSON.stringify(payload) });
}

// ====== Conversation ======

export type ConvCorrection = { original: string; correction: string; explanation: string };
export type ConvReply = { response: string; corrections: ConvCorrection[] };
export type ConvMessage = { role: "user" | "ai"; text: string; corrections?: ConvCorrection[] };

export function conversationReply(payload: {
  language: string;
  text: string;
  history: { role: string; text: string }[];
}): Promise<ConvReply> {
  return jsonRequest("/api/conversation/reply/", { method: "POST", body: JSON.stringify(payload) });
}

export function conversationText(payload: {
  language: string;
  book_id?: number;
}): Promise<{ text: string; source: string; book_title?: string; lesson_title?: string }> {
  return jsonRequest("/api/conversation/text/", { method: "POST", body: JSON.stringify(payload) });
}

// ====== Support ======

export type SupportMessage = { id: number; from_admin: boolean; body: string; created_at: string };
export type SupportThread = {
  id: number;
  messages: SupportMessage[];
  created_at: string;
  updated_at: string;
};

export function fetchSupportThread(): Promise<SupportThread> {
  return jsonRequest("/api/support/thread/", { method: "GET" });
}

export function sendSupportMessage(body: string): Promise<SupportThread> {
  return jsonRequest("/api/support/thread/", { method: "POST", body: JSON.stringify({ body }) });
}

/** The raw shape PushManager.subscribe() resolves to — passed straight
 * through to the backend (see PushSubscriptionSerializer). */
export type PushSubscriptionJSON = {
  endpoint: string;
  keys: { p256dh: string; auth: string };
};

export function subscribeToSupportPush(subscription: PushSubscriptionJSON): Promise<void> {
  return jsonRequest<void>("/api/support/push-subscribe/", {
    method: "POST",
    body: JSON.stringify(subscription),
  });
}

export function unsubscribeFromSupportPush(endpoint: string): Promise<void> {
  return jsonRequest<void>("/api/support/push-subscribe/", {
    method: "DELETE",
    body: JSON.stringify({ endpoint }),
  });
}

// ====== Placement Test ======

export type PlacementLevel = "A1" | "A2" | "B1" | "B2" | "C1";

export type PlacementQuestion = {
  id: number;
  order: number;
  section: "reading" | "listening";
  level_tag: PlacementLevel;
  /** Reading: shown up front. Listening: "" — only read aloud via speak(). */
  passage: string;
  audio_text: string;
  question_text: string;
  choices: string[];
};

export type StartPlacementResult = { attempt_id: number; questions: PlacementQuestion[] };

export function startPlacementTest(
  language: "de" | "en",
  length: "quick" | "full",
): Promise<StartPlacementResult> {
  return jsonRequest<StartPlacementResult>("/api/placement/start/", {
    method: "POST",
    body: JSON.stringify({ language, length }),
  });
}

export type PlacementResult = {
  estimated_level: PlacementLevel;
  correct_count: number;
  total_count: number;
  by_level: Record<PlacementLevel, { correct: number; total: number }>;
  /** The deck matching this result — submitting seeds the starter decks if
   * the account doesn't have them yet, so this is only null if the CEFR
   * level can't be mapped at all. */
  deck_id: number | null;
};

export function submitPlacementTest(
  attemptId: number,
  answers: { question_id: number; choice_index: number }[],
): Promise<PlacementResult> {
  return jsonRequest<PlacementResult>(`/api/placement/${attemptId}/submit/`, {
    method: "POST",
    body: JSON.stringify({ answers }),
  });
}

// ====== Notifications (study reminder) ======

/** Registers this browser's Web Push subscription against the current user. */
export function pushSubscribe(payload: { endpoint: string; p256dh: string; auth: string }): Promise<void> {
  return jsonRequest("/api/notifications/push-subscribe", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pushUnsubscribe(endpoint: string): Promise<void> {
  return jsonRequest("/api/notifications/push-unsubscribe", {
    method: "POST",
    body: JSON.stringify({ endpoint }),
  });
}

/** Starts (or restarts) the "Connect Telegram" handshake — returns a t.me
 * deep link; opening it and pressing Start links the user's chat_id. */
export function telegramConnect(): Promise<{ deep_link: string }> {
  return jsonRequest("/api/notifications/telegram/connect", { method: "POST" });
}

/** Polled after opening the deep link to detect when the handshake completes. */
export function telegramStatus(): Promise<{ connected: boolean }> {
  return jsonRequest("/api/notifications/telegram/status", { method: "GET" });
}

/** Unlinks the connected Telegram chat (the link itself, and any language
 * preference set via /lang, are kept — only chat_id is cleared). */
export function telegramDisconnect(): Promise<void> {
  return jsonRequest("/api/notifications/telegram/disconnect", { method: "POST" });
}

// ====== Study Buddy ======

export type StreakSummary = { today: number; streak: number };

/** A study buddy is one mutual pairing at a time — invite by email, the
 * other person accepts, then both see each other's today/streak numbers. */
export type BuddyState =
  | { status: "none" }
  | { status: "pending_sent"; email: string }
  | { status: "pending_received"; email: string }
  | {
      status: "accepted";
      buddy_email: string;
      me: StreakSummary;
      buddy: StreakSummary;
      nudged_today: boolean;
    };

export function fetchBuddy(): Promise<BuddyState> {
  return jsonRequest<BuddyState>("/api/buddy/", { method: "GET" });
}

export function inviteBuddy(email: string): Promise<BuddyState> {
  return jsonRequest<BuddyState>("/api/buddy/invite/", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function acceptBuddy(): Promise<BuddyState> {
  return jsonRequest<BuddyState>("/api/buddy/accept/", { method: "POST" });
}

/** Cancels a sent invite, declines a received one, or unpairs — same call
 * for all three, since the backend already knows which one applies. */
export function removeBuddy(): Promise<void> {
  return jsonRequest<void>("/api/buddy/", { method: "DELETE" });
}

export function nudgeBuddy(): Promise<{ nudged_today: boolean }> {
  return jsonRequest("/api/buddy/nudge/", { method: "POST" });
}

// ====== Classroom ======

/** One-to-many, asymmetric — unlike Study Buddy, a teacher can watch many
 * students and a student can have several teachers. */
export type ClassroomStudent = {
  id: number;
  student_email: string;
  status: "pending" | "accepted";
  student: StreakSummary | null;
};
export type ClassroomTeacher = { id: number; teacher_email: string };
export type ClassroomInvite = { id: number; teacher_email: string };

export function fetchMyStudents(): Promise<ClassroomStudent[]> {
  return jsonRequest("/api/classroom/students/", { method: "GET" });
}

export function fetchMyTeachers(): Promise<ClassroomTeacher[]> {
  return jsonRequest("/api/classroom/teachers/", { method: "GET" });
}

export function fetchClassroomInvites(): Promise<ClassroomInvite[]> {
  return jsonRequest("/api/classroom/invites/", { method: "GET" });
}

export function inviteStudent(email: string): Promise<ClassroomStudent> {
  return jsonRequest("/api/classroom/invite/", { method: "POST", body: JSON.stringify({ email }) });
}

export function acceptClassroomInvite(id: number): Promise<ClassroomTeacher> {
  return jsonRequest(`/api/classroom/${id}/accept/`, { method: "POST" });
}

/** Removes a link regardless of side — a teacher dropping a student, or a
 * student declining an invite / leaving an accepted classroom. */
export function removeClassroomLink(id: number): Promise<void> {
  return jsonRequest<void>(`/api/classroom/${id}/`, { method: "DELETE" });
}

/* --- Reels ---------------------------------------------------------------
 * A reel teaches a target language *in* a base language; the server only
 * returns ones matching what this user is learning AND already reads. See
 * lib/languages.ts and docs/plans/reels.md. */

export type Reel = {
  id: number;
  key: string;
  title: string;
  caption: string;
  hashtags: string[];
  video_url: string | null;
  poster_url: string | null;
  duration_seconds: number | null;
  source_username: string;
  source_name: string;
  source_avatar: string | null;
  /** One of ours rather than a scraped Instagram reel. */
  is_ours: boolean;
  target_language: string;
  base_language: string;
  /** Pre-formatted "German (Deutsch) · English" for the card. */
  teaches: string;
  level: string;
  /** The original post, kept for attribution even where it isn't reachable. */
  url: string;
  posted_at: string | null;
  saved: boolean;
  /** How "make cards from this reel" would run: "linked" = staff-curated
   *  deck (free), "ai" = caption-derived (one quota unit), null = hidden. */
  make_cards: "linked" | "ai" | null;
};

export type ReelFeed = {
  /** The user has never been asked what they're learning — show the picker
   *  instead of content rather than guessing a feed for them. */
  needs_language_prefs: boolean;
  results: Reel[];
  next_offset?: number | null;
  /** They've seen everything; the server replayed the library instead of
   *  handing back an empty screen. */
  caught_up?: boolean;
  suggested_known_languages?: string[];
};

export function fetchReels(
  opts: { offset?: number; all?: boolean; lang?: string } = {},
): Promise<ReelFeed> {
  const params = new URLSearchParams();
  if (opts.offset) params.set("offset", String(opts.offset));
  if (opts.all) params.set("all", "1");
  // Per-language feed for multi-language learners; the server ignores
  // languages the user isn't actually learning.
  if (opts.lang) params.set("lang", opts.lang);
  const qs = params.toString();
  return jsonRequest<ReelFeed>(`/api/reels/${qs ? `?${qs}` : ""}`, { method: "GET" });
}

export function markReelSeen(id: number): Promise<{ ok: boolean }> {
  return jsonRequest(`/api/reels/${id}/seen/`, { method: "POST", body: "{}" });
}

export function toggleReelSaved(id: number): Promise<{ saved: boolean }> {
  return jsonRequest(`/api/reels/${id}/save/`, { method: "POST", body: "{}" });
}

export function fetchSavedReels(): Promise<{ results: Reel[] }> {
  return jsonRequest<{ results: Reel[] }>("/api/reels/saved/", { method: "GET" });
}

/** The home card's badge — a bare count, never a feed serialisation. */
export function fetchReelsUnseenCount(): Promise<{ count: number }> {
  return jsonRequest<{ count: number }>("/api/reels/unseen-count/", { method: "GET" });
}

/** "Please add this Instagram account" — staff review it in the admin.
 * `status`: "ok" (submitted), "exists" (we already watch it), "pending"
 * (this user already suggested it). */
export function suggestReelSource(payload: {
  username: string;
  target_language: string;
  base_language: string;
}): Promise<{ status: "ok" | "exists" | "pending" }> {
  return jsonRequest(`/api/reels/suggest-source/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Turn the reel into a deck of cards in the user's account. Costs one unit
 * of the daily AI quota unless the reel carries a staff-curated deck (or the
 * user already took these cards — repeats are free and idempotent). */
export function makeCardsFromReel(id: number): Promise<{ deck: number }> {
  return jsonRequest<{ deck: number }>(`/api/reels/${id}/make-cards/`, {
    method: "POST",
    body: "{}",
  });
}

// ====== Podcasts ======
// Private-by-default library (see backend apps/podcasts). Transcripts carry
// word timings and precomputed glosses, so playback and lookups need no AI.

/** A transcript word: [text] when untimed, or [text, start, end] in seconds. */
export type PodcastWord = [string] | [string, number, number];
export type PodcastSentence = { i: number; a: number | null; b: number | null; w: PodcastWord[] };
export type PodcastBlock = { k: "h" | "p"; sp: string | null; s: PodcastSentence[] };
export type PodcastTranscript = { v: number; title: string; duration: number; blocks: PodcastBlock[] };

/** One word as glossed in context: [token index, lemma, fa, en, part of speech?]. */
export type PodcastWordGloss = [number, string, string, string, string?];
export type PodcastGlossary = {
  v?: number;
  sentences?: Record<string, { fa?: string; en?: string; w?: PodcastWordGloss[] }>;
};

export type PodcastAccessState = "granted" | "pending" | "rejected" | "revoked" | "none";

/** A source card (e.g. a Telegram channel): credit, contents and this user's access. */
export type PodcastSourceCard = {
  slug: string;
  name: string;
  handle: string;
  url: string;
  access: "request" | "open" | "private";
  series: { slug: string; title: string; description: string; publisher: string }[];
  episode_count: number;
  levels: string[];
  access_state: PodcastAccessState;
};

export type PodcastEpisode = {
  id: number;
  source: string;
  series: string;
  series_title: string;
  number: number;
  title: string;
  level: string;
  published_at: string | null;
  duration_seconds: number;
  listened: boolean;
  listened_at: string | null;
  position: number;
};

/** A user's own collection of podcasts: private to them and whoever joins through its link, or public. */
export type PodcastFolderCard = {
  slug: string;
  name: string;
  is_owner: boolean;
  is_public: boolean;
  /** How many people joined through the link; always 0 for anyone but the owner. */
  people_count: number;
  /** You joined it through its link. */
  shared_with_me: boolean;
  podcasts: { slug: string; title: string; description: string; publisher: string; url: string; feed_url: string }[];
  episode_count: number;
  listened_count: number;
};
export type PodcastFolderDetail = PodcastFolderCard & { episodes: PodcastEpisode[] };

export type PodcastEpisodeDetail = PodcastEpisode & {
  source_info: { slug: string; name: string; handle: string; url: string };
  /** Set when the episode is in a folder; its audio then comes from the publisher. */
  folder: { slug: string; name: string; is_owner: boolean; is_public: boolean } | null;
  publisher: string;
  /** The source's own post for this episode (e.g. https://t.me/dhochd/69). */
  source_post_url: string;
  description: string;
  /** The same episode on the publisher's YouTube channel, or "". */
  youtube_id: string;
  /** The publisher's own page with the episode's text, or "". */
  text_url: string;
  /** The folder's owner shared it without the text, so the text fields are empty. */
  text_withheld: boolean;
  /** Without `blocks` when there's no transcript (podcasts in folders). */
  transcript: Partial<PodcastTranscript>;
  glossary: PodcastGlossary;
  audio_url: string | null;
  pdf_url: string | null;
};

/** Media links come back as API paths; this makes them loadable by <audio>/<a>. */
export function podcastMediaUrl(path: string | null): string | null {
  return path ? API_BASE_URL + path : null;
}

export function fetchPodcasts(): Promise<{
  sources: PodcastSourceCard[];
  folders: PodcastFolderCard[];
  episodes: PodcastEpisode[];
}> {
  return jsonRequest("/api/podcasts/", { method: "GET" });
}

const folderPath = (slug: string) => `/api/podcasts/folders/${encodeURIComponent(slug)}/`;

export function fetchPodcastFolder(slug: string): Promise<PodcastFolderDetail> {
  return jsonRequest(folderPath(slug), { method: "GET" });
}

export function updatePodcastFolder(
  slug: string,
  payload: { name?: string; is_public?: boolean },
): Promise<PodcastFolderCard> {
  return jsonRequest(folderPath(slug), { method: "PATCH", body: JSON.stringify(payload) });
}

export function deletePodcastFolder(slug: string): Promise<void> {
  return jsonRequest(folderPath(slug), { method: "DELETE" });
}

export function podcastFolderLink(slug: string, method: ShareLinkMethod): Promise<ShareLinkState> {
  return jsonRequest(`${folderPath(slug)}link/`, { method });
}

/** The owner decides whether someone in the folder also gets the episodes' text. */
export function setPodcastFolderTranscript(slug: string, email: string, transcript: boolean): Promise<ShareLinkState> {
  return jsonRequest(`${folderPath(slug)}shares/`, { method: "PATCH", body: JSON.stringify({ email, transcript }) });
}

/** The owner takes someone out of the folder. */
export function removeFromPodcastFolder(slug: string, email: string): Promise<ShareLinkState> {
  return jsonRequest(`${folderPath(slug)}shares/`, { method: "DELETE", body: JSON.stringify({ email }) });
}

/** Take yourself out of a folder you joined. */
export function leavePodcastFolder(slug: string): Promise<void> {
  return jsonRequest(`${folderPath(slug)}shares/`, { method: "DELETE" });
}

/** What a folder's link leads to. No account needed; 404 = no such link, 410 = turned off. */
export function fetchSharedFolder(token: string): Promise<{ name: string; episode_count: number }> {
  return jsonRequest(`/api/podcasts/shared/${encodeURIComponent(token)}/`, { method: "GET" });
}

/** Get access to the link's folder. Safe to repeat. */
export function joinSharedFolder(token: string): Promise<{ folder: string; is_owner: boolean; created: boolean }> {
  return jsonRequest(`/api/podcasts/shared/${encodeURIComponent(token)}/join/`, { method: "POST" });
}

/** Adds the podcast behind an RSS feed, or refreshes it if the folder has it. */
export function addPodcastToFolder(
  slug: string,
  url: string,
): Promise<{ podcast: string; created: number; updated: number }> {
  return jsonRequest(`${folderPath(slug)}podcasts/`, { method: "POST", body: JSON.stringify({ url }) });
}

export function removePodcastFromFolder(slug: string, podcast: string): Promise<void> {
  return jsonRequest(`${folderPath(slug)}podcasts/${encodeURIComponent(podcast)}/`, { method: "DELETE" });
}

export function fetchPodcastSummary(): Promise<{ sources: number; episodes: number; listened: number }> {
  return jsonRequest("/api/podcasts/summary/", { method: "GET" });
}

export function requestPodcastAccess(source: string): Promise<{ status: PodcastAccessState | "approved" }> {
  return jsonRequest(`/api/podcasts/sources/${encodeURIComponent(source)}/request-access/`, { method: "POST" });
}

/** "Report / request removal" for a source or one of its episodes. */
export function reportPodcast(payload: { source: string; episode?: number; message?: string }): Promise<{ ok: boolean }> {
  return jsonRequest("/api/podcasts/report/", { method: "POST", body: JSON.stringify(payload) });
}

export function fetchPodcastEpisode(id: number): Promise<PodcastEpisodeDetail> {
  return jsonRequest(`/api/podcasts/episodes/${id}/`, { method: "GET" });
}

export function savePodcastProgress(
  id: number,
  payload: { position?: number; listened?: boolean },
): Promise<{ position: number; listened: boolean; listened_at: string | null }> {
  return jsonRequest(`/api/podcasts/episodes/${id}/progress/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
