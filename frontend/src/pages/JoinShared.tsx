import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { ApiError, fetchSharedDeck, fetchSharedFolder, joinSharedDeck, joinSharedFolder } from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import { clearPendingShare, rememberPendingShare, type ShareKind } from "../lib/shareLink";

type Problem = "invalid" | "off" | "failed";
type Preview = { name: string; facts: string[] };

/** Where a share link lands. Signed in, it adds the deck or podcast folder and
 * moves on to it at once; otherwise it says what it is and leads through sign-in. */
export default function JoinShared({ kind }: { kind: ShareKind }) {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { user, isLoading } = useAuth();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  // One request, however often the effect below runs.
  const joining = useRef<Promise<[string, boolean]> | null>(null);
  const signedIn = !!user;
  const onboarded = !!user?.onboarded;
  const home = kind === "deck" ? "/app/decks" : "/app/podcasts";

  const load = useCallback(async () => {
    async function join(): Promise<[string, boolean]> {
      if (kind === "deck") {
        const r = await joinSharedDeck(token);
        return [`/app/decks/${r.deck}`, r.created];
      }
      const r = await joinSharedFolder(token);
      return [`/app/podcasts/folders/${r.folder}`, r.created];
    }
    async function look(): Promise<Preview> {
      if (kind === "folder") {
        const f = await fetchSharedFolder(token);
        return { name: f.name, facts: [t("podcasts.episodeCount", { count: f.episode_count })] };
      }
      const d = await fetchSharedDeck(token);
      const facts = [t("decks.cardCount", { count: d.card_count })];
      if (d.subdeck_count > 0) facts.push(t("decks.subdeckCount", { count: d.subdeck_count }));
      return { name: d.name, facts };
    }
    setProblem(null);
    try {
      if (signedIn && !onboarded) {
        // The welcome flow comes first, and brings them back here.
        rememberPendingShare(kind, token);
        navigate("/welcome", { replace: true });
      } else if (signedIn) {
        const [to, joined] = await (joining.current ??= join());
        clearPendingShare();
        navigate(to, { replace: true, state: { joined } });
      } else {
        setPreview(await look());
      }
    } catch (err) {
      joining.current = null;
      const status = err instanceof ApiError ? err.status : 0;
      if (status === 404 || status === 410) clearPendingShare();
      setProblem(status === 404 ? "invalid" : status === 410 ? "off" : "failed");
    }
  }, [kind, signedIn, onboarded, token, navigate, t]);

  useEffect(() => {
    if (!isLoading) load();
  }, [isLoading, load]);

  function signIn() {
    rememberPendingShare(kind, token);
    navigate("/auth/sign-in");
  }

  return (
    <main className="auth">
      <div className="auth__card joindeck">
        <img className="joindeck__logo" src="/cards.svg" width={56} height={56} alt="" />
        {problem ? (
          <>
            <h1>{t(`joinShare.${problem}Title`)}</h1>
            <p className="auth__sub">{t(`joinShare.${problem}Body`)}</p>
            {problem === "failed" ? (
              <button className="btn btn--primary btn--lg" onClick={load}>{t("joinShare.retry")}</button>
            ) : (
              <Link className="btn btn--primary btn--lg" to={signedIn ? home : "/"}>
                {t(!signedIn ? "joinShare.toHome" : kind === "deck" ? "joinShare.toDecks" : "joinShare.toPodcasts")}
              </Link>
            )}
          </>
        ) : preview && !signedIn ? (
          <>
            <p className="joindeck__kicker">{t(`joinShare.${kind}Kicker`)}</p>
            <h1 dir="auto">{preview.name}</h1>
            <p className="auth__sub">
              {preview.facts.join(" · ")}
            </p>
            <button className="btn btn--primary btn--lg" onClick={signIn}>{t(`joinShare.${kind}SignIn`)}</button>
            <p className="auth__hint">{t("joinShare.hint")}</p>
            <p className="auth__hint">{t("joinShare.ownerSees")}</p>
          </>
        ) : (
          <p className="auth__sub" role="status">{t(signedIn ? "joinShare.adding" : "common.loading")}</p>
        )}
      </div>
    </main>
  );
}
