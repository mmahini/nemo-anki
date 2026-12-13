import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { fetchSubscriptionPlans, submitSubscriptionClaim, type SubscriptionPlans } from "../auth/api";

export default function Subscribe() {
  const { t } = useTranslation();
  const { user, refreshUser } = useAuth();
  const sub = user?.subscription;

  const [data, setData] = useState<SubscriptionPlans | null>(null);
  const [tierKey, setTierKey] = useState<string>(sub?.tier ?? "basic");
  const [selected, setSelected] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSubscriptionPlans().then(setData).catch(() => {});
  }, []);

  const activeTier = data?.tiers.find((tr) => tr.key === tierKey) ?? data?.tiers[0] ?? null;

  function tierName(key: string) {
    return key === "pro" ? t("subscription.tierPro") : t("subscription.tierBasic");
  }

  async function onRequest() {
    if (!selected) {
      setError(t("subscription.selectPlanFirst"));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await submitSubscriptionClaim(selected);
      setSubmitted(true);
      refreshUser().catch(() => {});
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.error"));
    } finally {
      setSubmitting(false);
    }
  }

  const statusMsg = sub?.pending
    ? t("subscription.statusPending")
    : sub?.state === "active"
      ? t("subscription.statusActive", { days: sub.days_left })
      : sub?.state === "trial"
        ? t("subscription.statusTrial", { days: sub.days_left })
        : t("subscription.statusExpired");
  const statusTone = sub?.pending ? "pending" : sub?.state ?? "expired";
  const done = submitted || sub?.pending;

  return (
    <div className="subscribe">
      <h1>{t("subscription.pageTitle")}</h1>
      <p className="subscribe__sub">{t("subscription.pageSubtitle")}</p>

      <div className={`subscribe__status subscribe__status--${statusTone}`}>{statusMsg}</div>

      {done ? (
        <div className="panel subscribe__thanks">{t("subscription.paidThanks")}</div>
      ) : (
        <>
          <h2 className="subscribe__h2">{t("subscription.choosePlan")}</h2>

          <div className="subscribe__tiers">
            {data?.tiers.map((tr) => (
              <button
                key={tr.key}
                type="button"
                className={`tierpill ${tierKey === tr.key ? "tierpill--on" : ""}`}
                onClick={() => {
                  setTierKey(tr.key);
                  setSelected("");
                }}
              >
                <span className="tierpill__name">{tierName(tr.key)}</span>
                <span className="tierpill__meta">
                  {t("subscription.perDay", { limit: tr.daily_ai_limit })}
                </span>
              </button>
            ))}
          </div>
          <p className="subscribe__tierlimit">{t("subscription.tierDiff")}</p>

          <div className="subscribe__plans">
            {activeTier?.plans.map((p) => (
              <button
                key={p.key}
                type="button"
                className={`plancard ${selected === p.key ? "plancard--on" : ""}`}
                onClick={() => setSelected(p.key)}
              >
                <span className="plancard__price">${p.price_usd}</span>
                <span className="plancard__label">{p.label}</span>
              </button>
            ))}
          </div>

          {error && <p className="auth__error">{error}</p>}
          <button className="btn btn--primary btn--lg subscribe__request" onClick={onRequest} disabled={submitting}>
            {submitting ? t("subscription.submitting") : t("subscription.requestBtn")}
          </button>
          <p className="subscribe__txhint">{t("subscription.requestHint")}</p>
        </>
      )}

      <Link to="/app" className="subscribe__back">{t("subscription.backToApp")}</Link>
    </div>
  );
}
