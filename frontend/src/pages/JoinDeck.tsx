import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { ApiError, fetchSharedDeck, joinSharedDeck, type SharedDeckPreview } from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import { clearPendingDeck, rememberPendingDeck } from "../lib/deckLink";

type Problem = "invalid" | "off" | "failed";

/** Where a deck share link lands. Signed in, it adds the deck and moves on to
 * it at once; otherwise it says what the deck is and leads through sign-in. */
export default function JoinDeck() {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { user, isLoading } = useAuth();
  const [preview, setPreview] = useState<SharedDeckPreview | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const signedIn = !!user;
  const onboarded = !!user?.onboarded;

  const load = useCallback(async () => {
    setProblem(null);
    try {
      if (signedIn && !onboarded) {
        // The welcome flow comes first, and brings them back here.
        rememberPendingDeck(token);
        navigate("/welcome", { replace: true });
      } else if (signedIn) {
        const res = await joinSharedDeck(token);
        clearPendingDeck();
        navigate(`/app/decks/${res.deck}`, { replace: true, state: { joined: res.created } });
      } else {
        setPreview(await fetchSharedDeck(token));
      }
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      if (status === 404 || status === 410) clearPendingDeck();
      setProblem(status === 404 ? "invalid" : status === 410 ? "off" : "failed");
    }
  }, [signedIn, onboarded, token, navigate]);

  useEffect(() => {
    if (!isLoading) load();
  }, [isLoading, load]);

  function signIn() {
    rememberPendingDeck(token);
    navigate("/auth/sign-in");
  }

  return (
    <main className="auth">
      <div className="auth__card joindeck">
        <img className="joindeck__logo" src="/cards.svg" width={56} height={56} alt="" />
        {problem ? (
          <>
            <h1>{t(`joinDeck.${problem}Title`)}</h1>
            <p className="auth__sub">{t(`joinDeck.${problem}Body`)}</p>
            {problem === "failed" ? (
              <button className="btn btn--primary btn--lg" onClick={load}>{t("joinDeck.retry")}</button>
            ) : (
              <Link className="btn btn--primary btn--lg" to={signedIn ? "/app/decks" : "/"}>
                {t(signedIn ? "joinDeck.toDecks" : "joinDeck.toHome")}
              </Link>
            )}
          </>
        ) : preview && !signedIn ? (
          <>
            <p className="joindeck__kicker">{t("joinDeck.kicker")}</p>
            <h1 dir="auto">{preview.name}</h1>
            <p className="auth__sub">
              {t("decks.cardCount", { count: preview.card_count })}
              {preview.subdeck_count > 0 && <> · {t("decks.subdeckCount", { count: preview.subdeck_count })}</>}
            </p>
            <button className="btn btn--primary btn--lg" onClick={signIn}>{t("joinDeck.signIn")}</button>
            <p className="auth__hint">{t("joinDeck.hint")}</p>
          </>
        ) : (
          <p className="auth__sub" role="status">{t(signedIn ? "joinDeck.adding" : "common.loading")}</p>
        )}
      </div>
    </main>
  );
}
