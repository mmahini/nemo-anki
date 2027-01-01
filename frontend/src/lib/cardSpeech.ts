import type { Card, CardType } from "../auth/api";

/** The front as it should be read aloud. Perfekt cards may mark a separable
 * prefix with a dot ("an.rufen"), which TTS would read as two words. */
export function speakableFront(card: { front: string; card_type: CardType }): string {
  const text = (card.front || "").trim();
  return card.card_type === "perfekt" ? text.replace(/(\p{L})\.(\p{L})/gu, "$1$2") : text;
}

/** A Perfekt answer read aloud: "habe … gekauft" -> "habe gekauft". */
export function speakablePerfekt(back: string): string {
  return (back || "").replace(/\s*(…|\.{2,})\s*/g, " ").trim();
}

/** What to read aloud on the FRONT (prompt) of a card during review, or null
 * when it shouldn't auto-play. We read the front term in the card's language
 * (falling back to the deck's). A reverse card's prompt is the meaning,
 * not the target-language term, so we skip auto-reading it. */
export function promptSpeech(card: Card): { text: string; lang: string } | null {
  if (card.direction === "reverse") return null;
  // A grouped grammar card's front is a title, in whatever language.
  if (card.table?.kind === "forms") return null;
  const text = speakableFront(card);
  if (!text) return null;
  return { text, lang: card.language || card.deck_language || "" };
}
