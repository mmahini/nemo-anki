import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

/** Title of a page opened from the account menu, with its way back to Home:
 * these pages have no tab bar, and an installed app has no browser button. */
export default function PageHead({ title }: { title: string }) {
  const { t } = useTranslation();
  return (
    <div className="pagehead">
      <h1>{title}</h1>
      <Link className="btn btn--ghost btn--sm" to="/app">{t("nav.backHome")}</Link>
    </div>
  );
}
