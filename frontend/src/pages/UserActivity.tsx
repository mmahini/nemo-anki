import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { fetchUserActivity, type UserActivityRange, type UserActivityReport } from "../auth/api";
import PageHead from "../components/PageHead";
import { fmtCount } from "../components/charts";
import { level } from "../components/ReviewActivity";
import { uiLanguage } from "../i18n";

const RANGES: UserActivityRange[] = [7, 10, 14, 30];
const PAGE = 100;

/** Owner only: which users were active on which of the last days, as a streak
 * strip per user, the most active first. */
export default function UserActivity() {
  const { user } = useAuth();
  const { t, i18n } = useTranslation();
  const [range, setRange] = useState<UserActivityRange>(10);
  const [everyone, setEveryone] = useState(false);
  const [shown, setShown] = useState(PAGE);
  const [data, setData] = useState<UserActivityReport | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const allowed = !!user?.can_view_user_activity;

  useEffect(() => {
    if (!allowed) return;
    let stale = false;
    setRefreshing(true);
    setError(null);
    fetchUserActivity(range)
      .then((res) => !stale && setData(res))
      .catch((err) => !stale && setError(err instanceof Error ? err.message : t("common.error")))
      .finally(() => !stale && setRefreshing(false));
    return () => {
      stale = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [range, allowed]);

  if (user && !allowed) return <Navigate to="/app" replace />;

  const fmt = (opts: Intl.DateTimeFormatOptions) => {
    const f = new Intl.DateTimeFormat(uiLanguage(i18n.language).locale, { ...opts, numberingSystem: "latn" });
    return (iso: string) => f.format(new Date(iso + "T00:00:00"));
  };
  const weekday = fmt({ weekday: "narrow" });
  const dayNumber = fmt({ day: "numeric" });
  const fullDay = fmt({ weekday: "short", day: "numeric", month: "short" });
  const date = fmt({ day: "numeric", month: "short" });

  const rows = data ? (everyone ? data.users : data.users.filter((u) => u.active_days > 0)) : [];

  // A month of days is drawn smaller, with a date on every fifth day only.
  const dense = (data?.days.length ?? 0) > 14;
  const labelled = (i: number) => !dense || (data!.days.length - 1 - i) % 5 === 0;

  return (
    <div className={`useract${dense ? " useract--dense" : ""}${refreshing ? " useract--refreshing" : ""}`}>
      <PageHead title={t("userActivity.title")} />
      <p className="stats__sub">{t("userActivity.subtitle")}</p>

      <div className="useract__filters">
        <div className="stats__filters" role="group" aria-label={t("stats.rangeLabel")}>
          {RANGES.map((n) => (
            <button
              key={n}
              className={`rangepill ${range === n ? "rangepill--on" : ""}`}
              aria-pressed={range === n}
              onClick={() => setRange(n)}
            >
              {t("userActivity.range", { n })}
            </button>
          ))}
        </div>
        <div className="stats__filters" role="group" aria-label={t("userActivity.user")}>
          {[false, true].map((all) => (
            <button
              key={String(all)}
              className={`rangepill ${everyone === all ? "rangepill--on" : ""}`}
              aria-pressed={everyone === all}
              onClick={() => {
                setEveryone(all);
                setShown(PAGE);
              }}
            >
              {t(all ? "userActivity.showAll" : "userActivity.showActive")}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="panel panel--error">{error}</div>}
      {!data && !error && <div className="panel">{t("common.loading")}</div>}

      {data && (
        <>
          <div className="useract__totals">
            {[
              { label: t("userActivity.activeToday"), value: data.days[data.days.length - 1].active_users },
              { label: t("userActivity.activeInRange"), value: data.active_users },
            ].map((tile) => (
              <div className="tile" key={tile.label}>
                <span className="tile__label">{tile.label}</span>
                <span className="tile__value">{fmtCount(tile.value)}</span>
                <span className="tile__sub">{t("userActivity.ofTotal", { total: fmtCount(data.total_users) })}</span>
              </div>
            ))}
          </div>

          <div className="chartcard useract__table">
            {rows.length === 0 ? (
              <p className="chartcard__empty">{t("userActivity.empty")}</p>
            ) : (
              <table className="datatable">
                <thead>
                  <tr>
                    <th>{t("userActivity.user")}</th>
                    <th>
                      {/* Always oldest to newest from the left, like the streak bar. */}
                      <div className="useract__days" dir="ltr">
                        {data.days.map((d, i) => (
                          <span
                            key={d.date}
                            className={`useract__day${i === data.days.length - 1 ? " useract__day--today" : ""}`}
                            title={fullDay(d.date)}
                          >
                            {labelled(i) && (
                              <>
                                <span>{weekday(d.date)}</span>
                                <span>{dayNumber(d.date)}</span>
                              </>
                            )}
                          </span>
                        ))}
                      </div>
                    </th>
                    <th>{t("userActivity.activeDays")}</th>
                    <th>{t("userActivity.streak")}</th>
                    <th>{t("userActivity.cards")}</th>
                    <th>{t("userActivity.lastActive")}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="useract__perdayrow">
                    <td>{t("userActivity.perDay")}</td>
                    <td className="useract__strip">
                      <div className="useract__days" dir="ltr">
                        {data.days.map((d) => (
                          <span key={d.date} className="useract__perday" title={fullDay(d.date)}>
                            {d.active_users}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td colSpan={4} />
                  </tr>
                  {rows.slice(0, shown).map((u) => (
                    <tr key={u.id}>
                      <td>
                        <span className="useract__user" title={u.email}><bdi>{u.display_name || u.email}</bdi></span>
                        {u.display_name && <span className="useract__user useract__email"><bdi>{u.email}</bdi></span>}
                      </td>
                      <td className="useract__strip">
                        <div className="useract__days" dir="ltr">
                          {u.days.map((d, i) => {
                            const day = fullDay(data.days[i].date);
                            const label = d.reviews
                              ? t("userActivity.dayCards", { date: day, n: d.reviews })
                              : t(d.active ? "userActivity.dayActive" : "userActivity.dayOff", { date: day });
                            return (
                              <span
                                key={data.days[i].date}
                                className="streakbar__cell"
                                data-level={d.active ? Math.max(1, level(d.reviews)) : 0}
                                role="img"
                                aria-label={label}
                                title={label}
                              />
                            );
                          })}
                        </div>
                      </td>
                      <td data-label={t("userActivity.activeDays")}>
                        <bdi>{u.active_days}/{data.days.length}</bdi>
                      </td>
                      <td data-label={t("userActivity.streak")}>{u.streak > 0 ? `🔥 ${u.streak}` : "—"}</td>
                      <td data-label={t("userActivity.cards")}>{fmtCount(u.reviews)}</td>
                      <td data-label={t("userActivity.lastActive")}>
                        {u.last_active ? date(u.last_active) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {rows.length > shown && (
              <button className="btn btn--ghost btn--sm useract__more" onClick={() => setShown((n) => n + PAGE)}>
                {t("userActivity.more")}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}
