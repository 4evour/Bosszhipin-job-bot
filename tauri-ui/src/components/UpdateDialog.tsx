import { useEffect, useRef } from "react";
import type { UpdaterController } from "../hooks/useUpdater";
import {
  formatBytes,
  formatReleaseDate,
  versionLabel,
  type UpdateSummary,
} from "../lib/update";
import { useRunStore, useT } from "../store";
import ReleaseNotes from "./ReleaseNotes";

/** 更新详情弹窗：版本对比、发布日期、可滚动的更新内容、下载/安装进度与错误恢复。 */
export default function UpdateDialog({ updater }: { updater: UpdaterController }) {
  if (!updater.dialogOpen || !updater.update) return null;
  return <UpdateDialogContent updater={updater} update={updater.update} />;
}

function UpdateDialogContent({
  updater,
  update,
}: {
  updater: UpdaterController;
  update: UpdateSummary;
}) {
  const t = useT();
  const lang = useRunStore((state) => state.lang);
  const running = useRunStore((state) => state.running);
  const dialogRef = useRef<HTMLDivElement>(null);
  const busyRef = useRef(updater.busy);
  busyRef.current = updater.busy;
  const closeRef = useRef(updater.actions.closeDialog);
  closeRef.current = updater.actions.closeDialog;

  useEffect(() => {
    const active = document.activeElement;
    // 触发按钮（banner）在弹窗打开的同一次提交里被隐藏，浏览器随后把焦点挪到 body；
    // body 不算有效的“上一个焦点”，关窗时应回退到更新入口而不是聚焦 body。
    const previous =
      active instanceof HTMLElement && active !== document.body ? active : null;
    const dialog = dialogRef.current;
    dialog?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        if (!busyRef.current) closeRef.current();
        return;
      }
      if (event.key !== "Tab" || !dialog) return;
      const focusables = Array.from(
        dialog.querySelectorAll<HTMLElement>(
          'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((element) => element.getClientRects().length > 0);
      if (focusables.length === 0) {
        event.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement;
      if (event.shiftKey) {
        if (active === first || active === dialog || !dialog.contains(active)) {
          event.preventDefault();
          last.focus();
        }
      } else if (active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      const focusEntry = () => {
        const target =
          document.querySelector<HTMLElement>(".update-banner-action") ??
          document.querySelector<HTMLElement>(".update-check-btn");
        target?.focus();
      };
      if (previous && previous.isConnected) {
        previous.focus();
      } else {
        // 触发按钮（banner）在弹窗打开时被隐藏；关窗后等重渲染完成再把焦点交给更新入口。
        focusEntry();
        window.setTimeout(() => {
          if (!document.querySelector(".update-dialog")) focusEntry();
        }, 0);
      }
    };
  }, []);

  // 进入下载/安装阶段后焦点可能停在刚被禁用的按钮上，把焦点移回弹窗。
  useEffect(() => {
    if (updater.busy) dialogRef.current?.focus();
  }, [updater.busy]);

  const { phase, progress, error, busy } = updater;
  const dateLabel = formatReleaseDate(update.date, lang);
  const installError = phase === "install-error";
  const relaunchError = phase === "relaunch-error";
  const hasError = installError || relaunchError;
  const showProgress = phase === "downloading" || phase === "installing" || phase === "relaunching";

  let primaryLabel = t("update.installNow");
  if (phase === "downloading") primaryLabel = t("update.downloading");
  else if (phase === "installing") primaryLabel = t("update.installing");
  else if (phase === "relaunching") primaryLabel = t("update.relaunching");
  else if (installError) primaryLabel = t("update.retryInstall");
  else if (relaunchError) primaryLabel = t("update.retryRelaunch");
  const primaryDisabled = busy || updater.checking || running;
  const secondaryLabel = hasError ? t("update.closeAction") : t("update.later");
  const newVersion = versionLabel(update.version);
  const currentVersion = versionLabel(update.currentVersion || updater.version);

  function handlePrimary() {
    if (primaryDisabled) return;
    if (installError || relaunchError) updater.actions.retry();
    else updater.actions.install();
  }

  return (
    <div
      className="update-overlay"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) updater.actions.closeDialog();
      }}
    >
      <div
        ref={dialogRef}
        className="update-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="update-dialog-title"
        aria-describedby="update-dialog-summary"
        aria-busy={busy || undefined}
        tabIndex={-1}
      >
        <header className="update-dialog-header">
          <div className="update-dialog-heading">
            <p className="update-dialog-kicker">
              <span className="update-kicker-dot" aria-hidden="true" />
              {t("update.dialogKicker")}
            </p>
            <h2 id="update-dialog-title" className="update-dialog-title">
              {t("update.dialogTitle", { version: newVersion })}
            </h2>
          </div>
          <button
            type="button"
            className="update-close-btn"
            onClick={updater.actions.closeDialog}
            disabled={busy}
            aria-label={t("update.close")}
          >
            <span aria-hidden="true">×</span>
          </button>
        </header>

        <div id="update-dialog-summary" className="update-versions">
          <span className="update-version-pill">
            <span className="update-version-label">{t("update.currentVersionLabel")}</span>
            <span className="update-version-value">{currentVersion}</span>
          </span>
          <span className="update-version-arrow" aria-hidden="true">
            →
          </span>
          <span className="update-version-pill is-new">
            <span className="update-version-label">{t("update.newVersionLabel")}</span>
            <span className="update-version-value">{newVersion}</span>
          </span>
          {dateLabel && (
            <span className="update-release-date">
              {t("update.releasedOn", { date: dateLabel })}
            </span>
          )}
        </div>

        <section className="update-notes-section" aria-labelledby="update-notes-heading">
          <div className="update-notes-head">
            <div>
              <h3 id="update-notes-heading" className="update-notes-title">
                {t("update.whatsNew")}
              </h3>
              <p className="update-notes-subtitle">{t("update.whatsNewHint")}</p>
            </div>
          </div>
          <div
            className="update-notes-scroll"
            tabIndex={0}
            role="region"
            aria-label={t("update.notesRegion")}
          >
            <ReleaseNotes markdown={update.body ?? ""} emptyText={t("update.emptyNotes")} />
          </div>
        </section>

        {showProgress && (
          <UpdateProgress phase={phase} progress={progress} />
        )}

        {hasError && (
          <div className="update-alert" role="alert">
            <div className="update-alert-head">
              <span className="update-alert-mark" aria-hidden="true">
                !
              </span>
              <strong className="update-alert-title">
                {relaunchError ? t("update.relaunchErrorTitle") : t("update.installErrorTitle")}
              </strong>
            </div>
            <p className="update-alert-body">
              {relaunchError ? t("update.relaunchErrorBody") : t("update.installErrorBody")}
            </p>
            {error && (
              <p className="update-alert-detail">
                <span className="update-error-detail-label">{t("update.errorDetails")}</span>
                <code>{error}</code>
              </p>
            )}
          </div>
        )}

        <footer className="update-dialog-footer">
          {!busy && running && (
            <p
              id="update-running-hint"
              className="update-install-hint update-install-hint-blocked"
              role="status"
            >
              {t("update.runningBlocked")}
            </p>
          )}
          {!busy && !hasError && !running && (
            <p className="update-install-hint">
              {updater.isWindows ? t("update.hintWindows") : t("update.hintOther")}
            </p>
          )}
          <div className="update-dialog-actions">
            <button
              type="button"
              className="btn-secondary update-later-btn"
              onClick={updater.actions.closeDialog}
              disabled={busy}
            >
              {secondaryLabel}
            </button>
            <button
              type="button"
              className="btn-primary update-install-btn"
              onClick={handlePrimary}
              disabled={primaryDisabled}
              title={running && !busy ? t("update.runningBlocked") : undefined}
              aria-describedby={running && !busy ? "update-running-hint" : undefined}
            >
              {primaryLabel}
            </button>
          </div>
        </footer>
      </div>
    </div>
  );
}

function UpdateProgress({
  phase,
  progress,
}: {
  phase: "downloading" | "installing" | "relaunching";
  progress: UpdaterController["progress"];
}) {
  const t = useT();
  const { percent, contentLength, downloadedBytes } = progress;
  const steps = [t("update.stepDownload"), t("update.stepInstall"), t("update.stepRestart")];
  const activeStep = phase === "downloading" ? 0 : phase === "installing" ? 1 : 2;
  const knownTotal = contentLength !== null && contentLength > 0;

  let summary = t("update.downloading");
  let detail = "";
  if (phase === "downloading") {
    if (knownTotal && contentLength !== null) {
      detail = `${formatBytes(downloadedBytes)} / ${formatBytes(contentLength)}`;
    } else if (downloadedBytes > 0) {
      detail = t("update.progressDownloaded", { size: formatBytes(downloadedBytes) });
    } else {
      detail = t("update.progressPreparing");
    }
  } else if (phase === "installing") {
    summary = t("update.installing");
    const size = knownTotal && contentLength !== null ? contentLength : downloadedBytes;
    if (size > 0) detail = `${t("update.downloadComplete")} · ${formatBytes(size)}`;
  } else {
    summary = t("update.relaunching");
  }

  const valueText =
    percent !== null
      ? t("update.percent", { percent })
      : downloadedBytes > 0
        ? t("update.progressDownloaded", { size: formatBytes(downloadedBytes) })
        : t("update.downloading");

  return (
    <div className="update-progress" aria-live="polite">
      <ol className="update-steps" aria-label={t("update.stepsLabel")}>
        {steps.map((label, index) => {
          const stateClass =
            index < activeStep ? "is-done" : index === activeStep ? "is-active" : "is-pending";
          return (
            <li
              key={label}
              className={`update-step ${stateClass}`}
              aria-current={index === activeStep ? "step" : undefined}
            >
              <span className="update-step-index" aria-hidden="true">
                {index < activeStep ? "✓" : index + 1}
              </span>
              <span>{label}</span>
            </li>
          );
        })}
      </ol>
      <div className="update-progress-head">
        <span className="update-progress-label" role="status">
          {summary}
        </span>
        {phase === "downloading" && percent !== null && (
          <span className="update-progress-percent">
            {t("update.percent", { percent })}
          </span>
        )}
      </div>
      {phase === "downloading" ? (
        <div
          className={`update-progress-track${percent === null ? " is-indeterminate" : ""}`}
          role="progressbar"
          aria-label={t("update.progressLabel")}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent ?? undefined}
          aria-valuetext={valueText}
        >
          <div
            className="update-progress-fill"
            style={percent !== null ? { width: `${percent}%` } : undefined}
          />
        </div>
      ) : (
        <div className="update-progress-track is-complete" aria-hidden="true">
          <div className="update-progress-fill" style={{ width: "100%" }} />
        </div>
      )}
      <div className="update-progress-meta">
        {detail && <span>{detail}</span>}
        <span className="update-progress-keep">{t("update.keepOpen")}</span>
      </div>
    </div>
  );
}
