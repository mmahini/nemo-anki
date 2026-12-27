import i18n from "../i18n";

/** The API writes its error messages in English. This maps the ones people
 * actually meet to a text in the interface language. A message that isn't
 * listed (or a code such as "bad_url", which the page itself translates) is
 * passed on as it came. */
const KNOWN: Record<string, string> = {
  "OTP not found.": "errors.codeGone",
  "OTP already used.": "errors.codeGone",
  "OTP expired.": "errors.codeGone",
  "Too many attempts.": "errors.codeTries",
  "Incorrect code.": "errors.codeWrong",
  "You do not have permission to perform this action.": "errors.notAllowed",
  "Not found.": "errors.notFound",
  "Deck not found.": "errors.notFound",
  "Email is required.": "errors.emailMissing",
  "That's you.": "errors.ownEmail",
  "No user with that email yet.": "errors.noUser",
  "You've already invited this student.": "errors.alreadyInvited",
  "No pending invite to accept.": "errors.noInvite",
  "You already have a study buddy or a pending invite.": "errors.buddyHave",
  "That user already has a study buddy.": "errors.buddyTaken",
  "You don't have a study buddy yet.": "errors.buddyNone",
  "You've already nudged your buddy today.": "errors.buddyNudged",
  "Your buddy hasn't connected a notification channel yet.": "errors.buddyNoChannel",
  "No cards match these filters.": "errors.noMatchingCards",
  "Nothing to undo.": "errors.nothingToUndo",
  "That recording is too large (10 MB max).": "errors.audioTooBig",
  "File too large (60 MB max). Export a smaller deck.": "errors.ankiTooBig",
  "Couldn't read that package. Re-export it from Anki and try again.": "errors.ankiUnreadable",
  "Write something first.": "errors.writeFirst",
  "Message can't be empty.": "errors.writeFirst",
  "Couldn't build cards from this reel.": "reels.makeCardsFailed",
  "That doesn't look like an Instagram username.": "errors.notInstagram",
  "That's plenty of suggestions for one day — thank you!": "errors.enoughSuggestions",
  "A deck can't be moved under itself or its own sub-deck.": "errors.deckUnderItself",
  "This deck was shared with you view-only: only its owner can change it.": "errors.viewOnly",
  "Telegram reminders aren't configured yet.": "studyReminder.telegramUnavailable",
};

const AI_LIMIT = /^You've reached today's AI limit \((\d+)\)/;

export function apiErrorText(detail: unknown, status: number): string {
  if (typeof detail !== "string" || !detail)
    return status >= 500 ? i18n.t("errors.server") : i18n.t("errors.requestFailed", { status });
  const limit = AI_LIMIT.exec(detail);
  if (limit) return i18n.t("errors.aiLimit", { limit: limit[1] });
  return KNOWN[detail] ? i18n.t(KNOWN[detail]) : detail;
}

export function networkErrorText(): string {
  return i18n.t("errors.network");
}
