import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  ApiError,
  addPodcastToFolder,
  deletePodcastFolder,
  fetchPodcastFolder,
  removePodcastFromFolder,
  sharePodcastFolder,
  unsharePodcastFolder,
  updatePodcastFolder,
  type PodcastFolderCard,
  type PodcastFolderDetail,
} from "../auth/api";
import Modal from "../components/Modal";
import { FolderBadge, podcastErrorText } from "../components/PodcastFolders";
import PodcastReport from "../components/PodcastReport";
import PodcastRow from "../components/PodcastRow";

/**
 * One folder: its podcasts as tabs, and the chosen podcast's episodes in order.
 * The owner also gets the public/private switch, "Share" (the people who can see
 * it while it is private) and, under "Manage", adding a podcast by RSS link,
 * renaming and deleting.
 */
export default function PodcastFolder() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [folder, setFolder] = useState<PodcastFolderDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [managing, setManaging] = useState(false);
  const [sharing, setSharing] = useState(false);
  // Remembered per folder, so coming back from an episode lands on the same podcast.
  const tabKey = `podcasts.folder.${slug}`;
  const [tab, setTab] = useState(() => sessionStorage.getItem(tabKey) || "");

  const load = useCallback(
    () =>
      fetchPodcastFolder(slug)
        .then(setFolder)
        .catch((err) => {
          if (err instanceof ApiError && err.status === 404) setMissing(true);
          else setError(podcastErrorText(err, t));
        }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [slug],
  );
  useEffect(() => {
    load();
  }, [load]);

  function pick(podcast: string) {
    setTab(podcast);
    sessionStorage.setItem(tabKey, podcast);
  }

  async function togglePublic() {
    if (!folder) return;
    if (!folder.is_public && !window.confirm(t("podcasts.makePublicConfirm", { name: folder.name }))) return;
    setBusy(true);
    setError(null);
    try {
      const card = await updatePodcastFolder(slug, { is_public: !folder.is_public });
      setFolder((f) => f && { ...f, ...card });
    } catch (err) {
      setError(podcastErrorText(err, t));
    } finally {
      setBusy(false);
    }
  }

  const podcast = folder?.podcasts.find((p) => p.slug === tab) ?? folder?.podcasts[0];
  const episodes = folder?.episodes.filter((e) => e.series === podcast?.slug) ?? [];

  return (
    <div className="podcasts">
      <div className="podcasts__head">
        <button className="btn btn--ghost btn--sm" onClick={() => navigate("/app/podcasts")}>
          {t("podcasts.backToLibrary")}
        </button>
        {folder && (
          <>
            <h1><bdi>{folder.name}</bdi></h1>
            <p className="podcasts__lede">
              {t("podcasts.episodeCount", { count: folder.episode_count })} <FolderBadge folder={folder} />
            </p>
            {folder.owner_email && (
              <p className="podfolder__meta podowner__by">{t("podcasts.sharedBy", { email: folder.owner_email })}</p>
            )}
          </>
        )}
      </div>

      {missing && <p className="podcasts__empty">{t("podcasts.folderMissing")}</p>}
      {error && <p className="pod-error">{error}</p>}
      {!folder && !missing && !error && <p className="pod-muted">{t("common.loading")}</p>}

      {folder?.is_owner && (
        <div className="podowner">
          <p className="podowner__state">
            {folder.is_public
              ? t("podcasts.publicHelp")
              : folder.shared_with.length > 0
                ? t("podcasts.privateSharedHelp", { count: folder.shared_with.length })
                : t("podcasts.privateHelp")}
          </p>
          <div className="podowner__actions">
            <button className="btn btn--ghost btn--sm" onClick={() => setSharing(true)}>
              {t("podcasts.shareFolder")}
              {folder.shared_with.length > 0 && <span className="podcasts__count">{folder.shared_with.length}</span>}
            </button>
            <button className="btn btn--ghost btn--sm" onClick={togglePublic} disabled={busy}>
              {folder.is_public ? t("podcasts.makePrivate") : t("podcasts.makePublic")}
            </button>
            <button className="btn btn--ghost btn--sm" onClick={() => setManaging(true)}>
              {t("podcasts.manageFolder")}
            </button>
          </div>
        </div>
      )}

      {folder && folder.podcasts.length === 0 && (
        <p className="podcasts__empty">
          {folder.is_owner ? t("podcasts.emptyFolderOwner") : t("podcasts.emptyFolder")}
        </p>
      )}

      {folder && folder.podcasts.length > 1 && (
        <div className="podchips" role="group" aria-label={t("podcasts.seriesFilter")}>
          {folder.podcasts.map((p) => (
            <button
              key={p.slug}
              className={`podchip ${p === podcast ? "podchip--on" : ""}`}
              aria-pressed={p === podcast}
              onClick={() => pick(p.slug)}
            >
              <bdi>{p.title}</bdi>
            </button>
          ))}
        </div>
      )}

      {folder && podcast && (
        <>
          <div className="podcredit">
            {podcast.description && <p className="podep__about" dir="auto">{podcast.description}</p>}
            <p className="podcredit__line">
              {podcast.publisher && <>{t("podcasts.folderCredit", { name: podcast.publisher })} · </>}
              {t("podcasts.folderNotice")}
            </p>
            <div className="podcredit__links">
              {podcast.url && (
                <a href={podcast.url} target="_blank" rel="noreferrer noopener">{t("podcasts.podcastPage")}</a>
              )}
              {folder.is_public && !folder.is_owner && <PodcastReport source={folder.slug} />}
            </div>
          </div>
          <ul className="podlist">
            {episodes.map((e) => (
              <PodcastRow key={e.id} episode={e} inCourse />
            ))}
          </ul>
        </>
      )}

      {folder && sharing && (
        <ShareFolder
          folder={folder}
          onChanged={(card) => setFolder((f) => f && { ...f, ...card })}
          onClose={() => setSharing(false)}
        />
      )}
      {folder && managing && (
        <ManageFolder
          folder={folder}
          onChanged={load}
          onAdded={pick}
          onDeleted={() => navigate("/app/podcasts", { replace: true })}
          onClose={() => setManaging(false)}
        />
      )}
    </div>
  );
}

/** The people a folder is shared with: see them, add one by email, remove one, and
 *  choose for each whether they get the episodes' text. Without, unless said otherwise. */
function ShareFolder({
  folder,
  onChanged,
  onClose,
}: {
  folder: PodcastFolderDetail;
  onChanged: (card: PodcastFolderCard) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [transcript, setTranscript] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<PodcastFolderCard>) {
    setBusy(true);
    setError(null);
    try {
      onChanged(await action());
      return true;
    } catch (err) {
      setError(podcastErrorText(err, t));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault();
    if (await run(() => sharePodcastFolder(folder.slug, email.trim(), transcript))) {
      setEmail("");
      setTranscript(false); // asked anew for the next person
    }
  }

  return (
    <Modal title={t("podcasts.shareTitle")} onClose={onClose}>
      <form className="podform" onSubmit={add}>
        <label htmlFor="podshare">{t("podcasts.shareEmail")}</label>
        <input
          id="podshare"
          className="input"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="person@example.com"
          autoCapitalize="none"
          dir="ltr"
        />
        <fieldset className="podshare__choice">
          <legend>{t("podcasts.shareTranscriptQuestion")}</legend>
          {[false, true].map((value) => (
            <label key={String(value)}>
              <input
                type="radio"
                name="podshare-transcript"
                checked={transcript === value}
                onChange={() => setTranscript(value)}
              />
              {value ? t("podcasts.withTranscript") : t("podcasts.withoutTranscript")}
            </label>
          ))}
        </fieldset>
        <button className="btn btn--primary btn--sm podshare__submit" disabled={busy || !email.trim()}>
          {t("podcasts.shareFolder")}
        </button>
        <p className="podform__help">{folder.is_public ? t("podcasts.sharePublicHelp") : t("podcasts.shareHelp")}</p>
        {error && <p className="pod-error" role="alert">{error}</p>}
      </form>

      <h3 className="podshare__title">{t("podcasts.sharedWith", { count: folder.shared_with.length })}</h3>
      {folder.shared_with.length === 0 ? (
        <p className="pod-muted">{t("podcasts.notShared")}</p>
      ) : (
        <ul className="podmanage">
          {folder.shared_with.map((who) => (
            <li key={who}>
              <bdi className="podshare__who">{who}</bdi>
              <span className="podmanage__actions">
                <select
                  className="podshare__select"
                  value={folder.transcript_with.includes(who) ? "with" : "without"}
                  disabled={busy}
                  onChange={(e) => {
                    const value = e.target.value === "with";
                    run(() => sharePodcastFolder(folder.slug, who, value));
                  }}
                  aria-label={`${t("podcasts.shareTranscriptQuestion")} ${who}`}
                >
                  <option value="without">{t("podcasts.withoutTranscript")}</option>
                  <option value="with">{t("podcasts.withTranscript")}</option>
                </select>
                <button
                  type="button"
                  className="podreport__link"
                  disabled={busy}
                  onClick={() => run(() => unsharePodcastFolder(folder.slug, who))}
                  aria-label={`${t("podcasts.unshare")}: ${who}`}
                >
                  {t("podcasts.unshare")}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

function ManageFolder({
  folder,
  onChanged,
  onAdded,
  onDeleted,
  onClose,
}: {
  folder: PodcastFolderDetail;
  onChanged: () => Promise<void>;
  onAdded: (podcast: string) => void;
  onDeleted: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(folder.name);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState<"feed" | "other" | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(kind: "feed" | "other", action: () => Promise<void>) {
    setBusy(kind);
    setMessage(null);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(podcastErrorText(err, t));
    } finally {
      setBusy(null);
    }
  }

  function readFeed(feedUrl: string, isNew: boolean) {
    return run("feed", async () => {
      const r = await addPodcastToFolder(folder.slug, feedUrl);
      if (isNew) {
        setUrl("");
        onAdded(r.podcast);
      }
      await onChanged();
      setMessage(r.created ? t("podcasts.addedEpisodes", { count: r.created }) : t("podcasts.upToDate"));
    });
  }

  function add(e: FormEvent) {
    e.preventDefault();
    readFeed(url.trim(), true);
  }

  function rename(e: FormEvent) {
    e.preventDefault();
    run("other", async () => {
      await updatePodcastFolder(folder.slug, { name: name.trim() });
      await onChanged();
    });
  }

  function remove(podcast: string, title: string) {
    if (!window.confirm(t("podcasts.removePodcastConfirm", { name: title }))) return;
    run("other", async () => {
      await removePodcastFromFolder(folder.slug, podcast);
      await onChanged();
    });
  }

  function removeFolder() {
    if (!window.confirm(t("podcasts.deleteFolderConfirm", { name: folder.name }))) return;
    run("other", async () => {
      await deletePodcastFolder(folder.slug);
      onDeleted();
    });
  }

  return (
    <Modal title={t("podcasts.manageFolder")} onClose={onClose}>
      <form className="podform" onSubmit={add}>
        <label htmlFor="podfeed">{t("podcasts.addPodcast")}</label>
        <div className="podform__row">
          <input
            id="podfeed"
            className="input"
            type="url"
            inputMode="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://…"
            aria-label={t("podcasts.feedUrl")}
            dir="ltr"
          />
          <button className="btn btn--primary btn--sm" disabled={!!busy || !url.trim()}>{t("podcasts.add")}</button>
        </div>
        <p className="podform__help">{t("podcasts.feedHelp")}</p>
      </form>

      <div role="status">
        {busy === "feed" && <p className="pod-muted">{t("podcasts.adding")}</p>}
        {message && <p className="podform__ok">✓ {message}</p>}
        {error && <p className="pod-error">{error}</p>}
      </div>

      {folder.podcasts.length > 0 && (
        <ul className="podmanage">
          {folder.podcasts.map((p) => (
            <li key={p.slug}>
              <bdi>{p.title}</bdi>
              <span className="podmanage__actions">
                <button type="button" className="podreport__link" disabled={!!busy} onClick={() => readFeed(p.feed_url, false)}>
                  {t("podcasts.refresh")}
                </button>
                <button type="button" className="podreport__link" disabled={!!busy} onClick={() => remove(p.slug, p.title)}>
                  {t("podcasts.removePodcast")}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      <form className="podform" onSubmit={rename}>
        <label htmlFor="podrename">{t("podcasts.folderName")}</label>
        <div className="podform__row">
          <input id="podrename" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} dir="auto" />
          <button className="btn btn--ghost btn--sm" disabled={!!busy || !name.trim() || name.trim() === folder.name}>
            {t("podcasts.rename")}
          </button>
        </div>
      </form>

      <button type="button" className="btn btn--ghost btn--sm btn--danger" onClick={removeFolder} disabled={!!busy}>
        {t("podcasts.deleteFolder")}
      </button>
    </Modal>
  );
}
