import { useTranslation } from "react-i18next";

import type { DraftCard, FormsTable, GrammarTable, NounGender } from "../auth/api";
import GermanText from "./GermanText";
import SpeakButton from "./SpeakButton";

/** A grouped grammar card ("-- Genitiv für Nomen … --" in the import text):
 * the title is the front, its forms are the table's rows. */
export function isForms(table: GrammarTable | null | undefined): table is FormsTable {
  return table?.kind === "forms" && Array.isArray(table.rows);
}

/** Front: the rule's name and the meanings to put into it. */
export function FormsFront({ title, table }: { title: string; table: FormsTable }) {
  const { t } = useTranslation();
  const meanings = table.rows.map((r) => r[1]).filter(Boolean);
  return (
    <div className="face face--front">
      <div className="face__term face__term--m" dir="auto">{title}</div>
      {meanings.length > 0 && (
        <ol className="forms__prompts" dir="auto">
          {meanings.map((m, i) => <li key={i}>{m}</li>)}
        </ol>
      )}
      <div className="face__cue face__cue--neutral">{t("cardFace.formsCue", { n: table.rows.length })}</div>
    </div>
  );
}

/** Back: every form with its audio, meaning and what sets it apart. */
export function FormsBack({ table, lang }: { table: FormsTable; lang: string }) {
  const { t } = useTranslation();
  return (
    <ul className="forms">
      {table.rows.map(([form, meaning, note], i) => (
        <li key={i} className="forms__row">
          <div className="forms__main" dir="ltr">
            <span className="forms__form">
              <GermanText text={form} lang={lang} genders={table.genders?.[i]} />
            </span>
            <SpeakButton text={form} lang={lang} small title={t("cardEditor.hearForm")} />
          </div>
          {meaning && <div className="forms__meaning" dir="auto">{meaning}</div>}
          {note && <div className="forms__note" dir="auto">{note}</div>}
        </li>
      ))}
    </ul>
  );
}

/** The forms of a grouped card in the editor. Also offered on a plain grammar
 * card without a table, to turn it into a grouped one. */
export function FormsEditor({ value, onChange }: { value: DraftCard; onChange: (next: DraftCard) => void }) {
  const { t } = useTranslation();
  const table: FormsTable = isForms(value.table)
    ? value.table
    : { kind: "forms", headers: [], rows: [], genders: [] };
  const genders = table.rows.map((_, i) => table.genders?.[i] ?? []);

  function save(rows: string[][], nextGenders: NounGender[][]) {
    onChange({ ...value, table: rows.length ? { ...table, rows, genders: nextGenders } : null });
  }
  const edit = (i: number, col: number, text: string) =>
    save(
      table.rows.map((r, j) => (j === i ? [0, 1, 2].map((c) => (c === col ? text : r[c] ?? "")) : r)),
      // A changed form no longer matches its gender analysis.
      genders.map((g, j) => (j === i && col === 0 ? [] : g)),
    );
  const remove = (i: number) =>
    save(table.rows.filter((_, j) => j !== i), genders.filter((_, j) => j !== i));

  return (
    <div className="cardeditor__field">
      <span>{t("cardEditor.formsLabel")}</span>
      {table.rows.map((row, i) => (
        <div key={i} className="formseditor__row">
          {(["form", "meaning", "formNote"] as const).map((key, col) => (
            <input
              key={key}
              className="input input--sm"
              dir={col === 0 ? "ltr" : "auto"}
              value={row[col] ?? ""}
              onChange={(e) => edit(i, col, e.target.value)}
              placeholder={t(`cardEditor.${key}`)}
              aria-label={t(`cardEditor.${key}`)}
            />
          ))}
          <button
            type="button"
            className="conjeditor__del"
            onClick={() => remove(i)}
            title={t("cardEditor.removeRow")}
            aria-label={t("cardEditor.removeRow")}
          >
            ✕
          </button>
        </div>
      ))}
      <button
        type="button"
        className="btn btn--ghost btn--sm conjeditor__add"
        onClick={() => save([...table.rows, ["", "", ""]], [...genders, []])}
      >
        {t("cardEditor.addForm")}
      </button>
    </div>
  );
}
