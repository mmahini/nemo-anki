import type { Deck } from "../auth/api";

/* Decks get a stable accent colour: the deck's own colour when set, otherwise
 * picked from the palette by name so it survives reloads. */
const ACCENTS = ["#4c6ef5", "#12b886", "#e8590c", "#7048e8", "#1098ad", "#e64980", "#f59f00", "#37b24d"];

export function accentFor(d: Pick<Deck, "color" | "name">): string {
  if (d.color) return d.color;
  let h = 0;
  for (const ch of d.name) h = (h * 31 + ch.charCodeAt(0)) % 997;
  return ACCENTS[h % ACCENTS.length];
}

/** Every deck below `id`, at any depth. By parent, not by the name in front:
 * a deck joined through a link can have the same name as one of my own. */
export function decksBelow(decks: Deck[], id: number): Deck[] {
  const inside = new Set([id]);
  for (let grew = true; grew; ) {
    grew = false;
    for (const d of decks) {
      if (d.parent !== null && inside.has(d.parent) && !inside.has(d.id)) {
        inside.add(d.id);
        grew = true;
      }
    }
  }
  return decks.filter((d) => d.id !== id && inside.has(d.id));
}
