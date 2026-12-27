import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { aiLimitReached, useSubscription } from "../subscription/SubscriptionContext";

/** Shown once today's AI limit is used up, with the way to ask for more. The
 * reels feed has its own message, and the limit page needs no link to itself. */
export default function AiLimitBanner() {
  const { sub } = useSubscription();
  const { pathname } = useLocation();
  const { t } = useTranslation();

  if (!aiLimitReached(sub) || /^\/app\/(ai-limit|reels)\/?$/.test(pathname)) return null;
  return (
    <div className="subbanner">
      <span>{t("aiLimit.banner")}</span>
      <Link to="/app/ai-limit" className="subbanner__cta">
        {t("aiLimit.bannerCta")}
      </Link>
    </div>
  );
}
