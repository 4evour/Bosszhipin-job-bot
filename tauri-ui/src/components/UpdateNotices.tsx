import type { UpdaterController } from "../hooks/useUpdater";
import { formatReleaseDate, versionLabel } from "../lib/update";
import { useRunStore, useT } from "../store";

/** 页头下方提示条：发现新版本（醒目）与检查失败（可重试、可忽略）。 */
export default function UpdateNotices({ updater }: { updater: UpdaterController }) {
  const t = useT();
  const lang = useRunStore((state) => state.lang);
  if (!updater.ready) return null;
  const { phase, update, error, dialogOpen, actions } = updater;

  if (phase === "check-error") {
    return (
      <div className="update-banner update-banner-error" role="alert">
        <div className="update-banner-mark" aria-hidden="true">
          !
        </div>
        <div className="update-banner-text">
          <p className="update-banner-title">{t("update.checkErrorTitle")}</p>
          <p className="update-banner-body">{t("update.checkErrorBody")}</p>
          {error && (
            <p className="update-error-detail">
              <span className="update-error-detail-label">{t("update.errorDetails")}</span>
              <code>{error}</code>
            </p>
          )}
        </div>
        <div className="update-banner-actions">
          <button type="button" className="btn-secondary" onClick={actions.checkNow}>
            {t("update.retry")}
          </button>
          <button type="button" className="btn-ghost" onClick={actions.dismissCheckError}>
            {t("update.dismiss")}
          </button>
        </div>
      </div>
    );
  }

  if (!update || dialogOpen) return null;
  const dateLabel = formatReleaseDate(update.date, lang);
  const newVersion = versionLabel(update.version);
  const currentVersion = versionLabel(update.currentVersion || updater.version);
  return (
    <div className="update-banner" role="status">
      <div className="update-banner-mark" aria-hidden="true">
        ↑
      </div>
      <div className="update-banner-text">
        <p className="update-banner-title">
          {t("update.bannerTitle", { version: newVersion })}
        </p>
        <p className="update-banner-meta">
          {dateLabel
            ? t("update.bannerMeta", {
                current: currentVersion,
                date: dateLabel,
              })
            : t("update.bannerMetaNoDate", {
                current: currentVersion,
              })}
        </p>
      </div>
      <div className="update-banner-actions">
        <button
          type="button"
          className="btn-primary update-banner-action"
          onClick={actions.openDialog}
          disabled={updater.busy}
        >
          {t("update.bannerAction")}
        </button>
      </div>
    </div>
  );
}
