import type { UpdaterController } from "../hooks/useUpdater";
import { versionLabel } from "../lib/update";
import { useT } from "../store";

/** 页头右侧：当前版本号 + 检查更新 / 查看更新按钮 + 已是最新版本状态。 */
export default function UpdateControls({ updater }: { updater: UpdaterController }) {
  const t = useT();
  if (!updater.ready) return null;
  const { phase, checking, busy, hasUpdate, version } = updater;
  const currentVersion = versionLabel(version);
  let label = t("update.check");
  if (checking) label = t("update.checking");
  else if (hasUpdate) label = t("update.viewUpdate");
  const disabled = checking || busy;
  return (
    <div className="update-controls">
      <span
        className="version-chip"
        title={t("update.currentVersion", { version: currentVersion })}
      >
        <span className="version-chip-label">{t("update.versionLabel")}</span>
        <span className="version-chip-value">{currentVersion}</span>
      </span>
      {phase === "up-to-date" && (
        <span className="update-status-ok" role="status">
          <span aria-hidden="true">✓</span> {t("update.upToDate")}
        </span>
      )}
      <button
        type="button"
        className={`update-check-btn${hasUpdate ? " is-available" : ""}`}
        onClick={updater.actions.headerAction}
        disabled={disabled}
        aria-busy={checking || undefined}
        title={
          hasUpdate && updater.update
            ? t("update.bannerTitle", { version: versionLabel(updater.update.version) })
            : undefined
        }
      >
        {checking && <span className="update-spinner" aria-hidden="true" />}
        <span>{label}</span>
      </button>
    </div>
  );
}
