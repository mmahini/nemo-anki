import { useId } from "react";
import pictures from "../lib/prefixPictures.json";

/** The little drawing the Learn topic "separable-verbs" has for a prefix
 * (auf = up, aus = out of the box …): the dark dot moves, the purple arrow is
 * the prefix, grey is the place. The drawings are exported from the topic by
 * scripts/export_separable_verbs.mjs, so card and topic always match. */
export default function PrefixPicture({ prefix }: { prefix: string }) {
  // Several cards can be on one page; each needs its own arrow-head id.
  const id = `arrow${useId().replace(/[^\w-]/g, "")}`;
  const drawing = (pictures as Record<string, string>)[prefix];
  if (!drawing) return null;
  const head =
    `<defs><marker id="${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">` +
    `<path d="M0 0L10 5L0 10z" style="fill:var(--sep)"/></marker></defs>`;
  return (
    <svg
      className="face__prefixpic"
      viewBox="0 0 120 64"
      aria-hidden="true"
      // Our own static drawings, never user content.
      dangerouslySetInnerHTML={{ __html: head + drawing.split("ARROW").join(id) }}
    />
  );
}
