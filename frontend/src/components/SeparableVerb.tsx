import data from "../lib/separableVerbs.json";
import PrefixPicture from "./PrefixPicture";

type Meaning = { en: string; fa: string };
const BASES = data.bases as Record<string, Meaning & { pic: string }>;
const VERBS = data.verbs as Record<string, Meaning & { scene: string[] }>;

/** How the two halves make the meaning, as in the Learn topic:
 * [picture of auf] + [machen] = [door shut → open] aufmachen.
 * A verb the topic doesn't list shows its two halves without a scene.
 * *lang* is the language of the card's explanation; undefined shows no
 * meanings, because we only have them in English and Persian. */
export default function SeparableVerb({ prefix, base, lang }: { prefix: string; base: string; lang?: "en" | "fa" }) {
  const plain = BASES[base];
  const verb = VERBS[`${prefix}+${base}`];
  return (
    <div className="sepverb" dir="ltr">
      <div className="sepverb__row">
        <span className="sepverb__box">
          <PrefixPicture prefix={prefix} />
          <b className="sepverb__prefix">{prefix}</b>
        </span>
        <span className="sepverb__op">+</span>
        <span className="sepverb__box">
          {plain && <span className="sepverb__scene" aria-hidden="true">{plain.pic}</span>}
          <b>{base}</b>
          {plain && lang && <small dir="auto">{plain[lang]}</small>}
        </span>
      </div>
      <div className="sepverb__row">
        <span className="sepverb__op">=</span>
        <span className="sepverb__box sepverb__box--result">
          {verb && (
            <span className="sepverb__scene" aria-hidden="true">
              {verb.scene[0]} <i>→</i> {verb.scene[1]}
            </span>
          )}
          <b><span className="sepverb__prefix">{prefix}</span>{base}</b>
          {verb && lang && <small dir="auto">{verb[lang]}</small>}
        </span>
      </div>
    </div>
  );
}
