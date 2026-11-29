import { articleClass, detectArticle } from "../lib/article";

/** One synonym, gender-coloured by its OWN article: "die Sitzung" renders a
 * red "die" + red "Sitzung", "das Meeting" green — independent of the main
 * word's gender. Plain text when there's no article (verbs, adjectives…). */
export default function SynonymWord({ text }: { text: string }) {
  const d = detectArticle(text);
  if (!d) return <>{text}</>;
  const cls = articleClass(d.article);
  return (
    <span className="synword">
      <span className={`synword__art ${cls}`}>{d.article}</span> <span className={`synword__noun ${cls}`}>{d.rest}</span>
    </span>
  );
}

/** "= die Sitzung = das Meeting" — the inline form used in lists. */
export function SynonymList({ items }: { items: string[] }) {
  if (!items?.length) return null;
  return (
    <span className="cardrow__syn">
      {items.map((s) => (
        <span key={s}>
          {" = "}
          <SynonymWord text={s} />
        </span>
      ))}
    </span>
  );
}
