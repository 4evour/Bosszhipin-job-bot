import { useEffect, useMemo, useRef, useState } from "react";
import { Channel } from "@tauri-apps/api/core";
import { ipc, type BrowserChoice, type LoadedProfile, type ProfileSummary, type ProgressEvent, type RunConfig, type SendImageInfo } from "../lib/ipc";
import { LANGS, optionLabel, type Lang } from "../lib/i18n";
import {
  buildProfileData,
  DEFAULT_PROFILE_NAME,
  resolveProfileName,
  toggleCsvValue,
  type FilterPolicy,
  type ImageSendMode,
  type MatchMode,
  type Mode,
  type RuleForm,
  type Scope,
} from "../lib/profileForm";
import { eventLogLine, formatEventForDisplay } from "../lib/eventDisplay";
import { latestPayloadForJob } from "../lib/runView";
import { useRunStore, useT } from "../store";
import UpdateControls from "../components/UpdateControls";
import UpdateDialog from "../components/UpdateDialog";
import UpdateNotices from "../components/UpdateNotices";
import { useUpdater } from "../hooks/useUpdater";

const DEFAULT_GREETING =
  "";

const DEFAULT_RULE: RuleForm = {
  requiredKeywords: "",
  anyKeywords: "后端开发,AI,RAG,大模型",
  excludeKeywords: "销售,客服,培训",
  scope: "title",
  match: "contains",
  caseSensitive: false,
};

const CITY_OPTIONS = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京"];
const EDUCATION_OPTIONS = ["不限", "大专", "本科", "硕士"];
const BOSS_ACTIVE_OPTIONS = ["刚刚活跃", "今日活跃", "3日内活跃", "本周活跃"];
// 与后端 profile_io.MAX_SEND_IMAGE_BYTES 及 sendImage.formats 文案保持一致。
const MAX_SEND_IMAGE_BYTES = 10 * 1024 * 1024;

type ImagePreview = {
  path: string;
  name: string;
  size: number;
  format: string;
  dataUrl: string;
  width: number;
  height: number;
};

function formatBytes(bytes: number) {
  if (!Number.isFinite(bytes) || bytes < 0) return "-";
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function imageMeta(image: { format: string; width: number; height: number; size: number }) {
  const dimensions = image.width && image.height ? `${image.width} × ${image.height} · ` : "";
  return `${image.format} · ${dimensions}${formatBytes(image.size)}`;
}

function readFileAsDataUrl(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(reader.error || new Error("无法读取图片文件"));
    reader.readAsDataURL(file);
  });
}

function loadImageDimensions(dataUrl: string) {
  return new Promise<{ width: number; height: number }>((resolve) => {
    const image = new Image();
    image.onload = () => resolve({ width: image.naturalWidth, height: image.naturalHeight });
    image.onerror = () => resolve({ width: 0, height: 0 });
    image.src = dataUrl;
  });
}

export default function Dashboard() {
  const t = useT();
  const running = useRunStore((s) => s.running);
  const events = useRunStore((s) => s.events);
  const logs = useRunStore((s) => s.logs);
  const currentIndex = useRunStore((s) => s.currentIndex);
  const restoredStats = useRunStore((s) => s.restoredStats);
  const restoredCurrentJob = useRunStore((s) => s.restoredCurrentJob);
  const restoredLatestSkip = useRunStore((s) => s.restoredLatestSkip);
  const restoredLatestSent = useRunStore((s) => s.restoredLatestSent);
  const restoredPage = useRunStore((s) => s.restoredPage);
  const restoredPageFilters = useRunStore((s) => s.restoredPageFilters);
  const lang = useRunStore((s) => s.lang);
  const setLang = useRunStore((s) => s.setLang);
  const setRunning = useRunStore((s) => s.setRunning);
  const pushEvent = useRunStore((s) => s.pushEvent);
  const pushLog = useRunStore((s) => s.pushLog);
  const clear = useRunStore((s) => s.clear);
  const reviewPending = useRunStore((s) => s.reviewPending);
  const setReviewPending = useRunStore((s) => s.setReviewPending);
  const restoreRunState = useRunStore((s) => s.restoreRunState);
  const updater = useUpdater();

  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [profileName, setProfileName] = useState(DEFAULT_PROFILE_NAME);
  const [mode, setMode] = useState<Mode>("scan");
  const [browser, setBrowser] = useState<BrowserChoice>("auto");
  const [browserStatus, setBrowserStatus] = useState<string | null>(null);
  const [usrName, setUsrName] = useState("");
  const [label, setLabel] = useState("后端开发实习");
  const [startUrl, setStartUrl] = useState("");
  const [greeting, setGreeting] = useState(DEFAULT_GREETING);
  const [greetingPath, setGreetingPath] = useState("./greetings/default.txt");
  const [rule, setRule] = useState<RuleForm>(DEFAULT_RULE);
  const [cityValues, setCityValues] = useState("");
  const [educationValues, setEducationValues] = useState("");
  const [bossActiveValues, setBossActiveValues] = useState("");
  const [filterPolicy, setFilterPolicy] = useState<FilterPolicy>("warning");
  const [delayMin, setDelayMin] = useState("10");
  const [delayMax, setDelayMax] = useState("60");
  const [maxSent, setMaxSent] = useState("50");
  const [dailyLimit, setDailyLimit] = useState("80");
  const [dryRun, setDryRun] = useState(true);
  const [stopOnCaptcha, setStopOnCaptcha] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [imageEnabled, setImageEnabled] = useState(false);
  const [imageSendMode, setImageSendMode] = useState<ImageSendMode>("with_greeting");
  const [imageFile, setImageFile] = useState("");
  const [imagePreview, setImagePreview] = useState<ImagePreview | null>(null);
  const [imageError, setImageError] = useState<string | null>(null);
  const [imageBusy, setImageBusy] = useState(false);
  const [imageDragging, setImageDragging] = useState(false);
  const [profileLoading, setProfileLoading] = useState(false);

  const logRef = useRef<HTMLPreElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const imageLoadTokenRef = useRef(0);
  const imageUploadTokenRef = useRef(0);
  const imageBusyRef = useRef(false);
  const profileOpsRef = useRef(0);
  const imageOnly = imageEnabled && imageSendMode === "image_only";
  const greetingSkipped = imageOnly && mode !== "scan";
  const imageTargetProfile = resolveProfileName(profileName);
  const imageUploadDisabled = running || imageBusy || busy || profileLoading;
  const imageModesDisabled = !imageEnabled || imageUploadDisabled;
  const profileControlsDisabled = imageBusy || busy || profileLoading;

  useEffect(() => {
    refreshProfiles(profileName);
    ipc.getGreeting()
      .then(({ path, text }) => {
        setGreetingPath(toRepoRelativePath(path));
        if (text) setGreeting(text);
      })
      .catch((err) => setMessage(t("message.greetingReadFailed", { error: String(err) })));
    ipc.getRunState()
      .then(({ running, review, stats, current_job, latest_skip, latest_sent, page, page_filters }) => {
        setRunning(running);
        setReviewPending(review?.pending ?? null);
        restoreRunState({
          stats,
          currentJob: current_job ?? null,
          latestSkip: latest_skip ?? null,
          latestSent: latest_sent ?? null,
          page: page ?? null,
          pageFilters: page_filters ?? [],
        });
      })
      .catch(() => {});
  }, [setRunning]);

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [logs.length]);

  const eventStats = useMemo(() => summarizeEvents(events), [events]);
  const stats = events.length > 0 || !restoredStats ? eventStats : restoredStats;
  const currentJob = useMemo(() => latestJob(events) ?? restoredCurrentJob ?? undefined, [events, restoredCurrentJob]);
  const latestSkip = useMemo(
    () => latestPayloadForJob(events, "job_skipped", currentJob) ?? (events.length === 0 ? restoredLatestSkip : undefined) ?? undefined,
    [events, currentJob, restoredLatestSkip],
  );
  const latestSent = useMemo(
    () => latestPayloadForJob(events, "letter_sent", currentJob) ?? (events.length === 0 ? restoredLatestSent : undefined) ?? undefined,
    [events, currentJob, restoredLatestSent],
  );
  const pageState = useMemo(() => latestPayload(events, "page_opened") ?? restoredPage ?? undefined, [events, restoredPage]);
  const pageFilterStates = useMemo(() => {
    const current = events.filter((event) => event.kind === "page_filter").map((event) => event.payload);
    return current.length > 0 ? current : restoredPageFilters;
  }, [events, restoredPageFilters]);

  const statusText = running
    ? currentIndex
      ? t("status.runningIndex", { index: currentIndex })
      : t("status.starting")
    : t("status.idle");

  function beginProfileOp() {
    profileOpsRef.current += 1;
    setProfileLoading(true);
  }

  function endProfileOp() {
    profileOpsRef.current = Math.max(0, profileOpsRef.current - 1);
    if (profileOpsRef.current === 0) setProfileLoading(false);
  }

  async function refreshProfiles(preferredName?: string) {
    if (imageBusy || imageBusyRef.current) return;
    beginProfileOp();
    try {
      const result = await ipc.listProfiles();
      if (imageBusyRef.current) return;
      setProfiles(result.profiles);
      const nextName =
        preferredName && result.profiles.some((item) => item.name === preferredName)
          ? preferredName
          : result.profiles.some((item) => item.name === DEFAULT_PROFILE_NAME)
            ? DEFAULT_PROFILE_NAME
            : result.profiles[0]?.name;
      if (nextName) {
        setProfileName(nextName);
        await loadProfile(nextName);
      }
    } catch (err) {
      setMessage(t("message.profileReadFailed", { error: String(err) }));
    } finally {
      endProfileOp();
    }
  }

  async function loadProfile(name: string) {
    if (imageBusy || imageBusyRef.current) {
      // 上传进行中禁止回填 profile：旧上传的落盘/预览结果必须还能写回发起时
      // 的目标 profile，避免文件写入旧目录却因 token 失效成为孤立图片。
      setMessage(t("sendImage.switchBlocked"));
      return;
    }
    beginProfileOp();
    try {
      const profile = await ipc.getProfile(name);
      // getProfile 等待期间若已开始上传图片，丢弃这次回填结果，不能重置
      // 图片预览/上传 token；上传结束后用户可重新切换 profile。
      if (imageBusyRef.current) return;
      hydrateFromProfile(profile);
    } catch (err) {
      setMessage(t("message.profileLoadFailed", { error: String(err) }));
    } finally {
      endProfileOp();
    }
  }

  function resetImagePreview() {
    imageLoadTokenRef.current += 1;
    // profile 回填或移除图片会让正在进行的旧上传失去当前代次；同时显式
    // 释放其 busy 所有权，旧请求稍后结束也不能清掉新上传的忙碌态。
    imageUploadTokenRef.current += 1;
    imageBusyRef.current = false;
    setImageBusy(false);
    setImagePreview(null);
    setImageError(null);
  }

  async function hydrateImage(profileData: Record<string, unknown>) {
    const token = imageLoadTokenRef.current + 1;
    imageLoadTokenRef.current = token;
    const send = asRecord(profileData.send);
    const path = asString(send.image_file, "").trim();
    if (!path) {
      setImagePreview(null);
      setImageError(null);
      return;
    }
    try {
      const image = await ipc.getSendImage(path);
      const dimensions = await loadImageDimensions(image.data_url);
      if (imageLoadTokenRef.current !== token) return;
      setImagePreview({
        path: image.path,
        name: image.name,
        size: image.size,
        format: image.format,
        dataUrl: image.data_url,
        width: dimensions.width,
        height: dimensions.height,
      });
      setImageError(null);
    } catch (err) {
      if (imageLoadTokenRef.current !== token) return;
      setImagePreview(null);
      setImageError(t("sendImage.error.loadFailed", { error: String(err) }));
    }
  }

  function hydrateFromProfile(profile: LoadedProfile) {
    if (imageBusyRef.current) return;
    const data = profile.data;
    const search = asRecord(data.search);
    const filters = asRecord(asRecord(data.filters).title);
    const required = asRecord(filters.required);
    const any = asRecord(filters.any);
    const exclude = asRecord(filters.exclude);
    const send = asRecord(data.send);
    const pageFilters = asRecord(data.page_filters);

    setLabel(asString(search.query, label));
    setStartUrl(asString(search.start_url, startUrl));
    setMode(asMode(send.mode, mode));
    setGreetingPath(asString(send.greeting_file, greetingPath));
    setDelayMin(asString(send.delay_min, delayMin));
    setDelayMax(asString(send.delay_max, delayMax));
    setMaxSent(asString(send.max_sent, maxSent));
    setDailyLimit(asString(send.daily_sent_limit, dailyLimit));
    setStopOnCaptcha(asBool(send.stop_on_captcha, stopOnCaptcha));
    const rawImageMode = asString(send.image_mode, "off");
    const imageMode =
      rawImageMode === "with_greeting" || rawImageMode === "image_only" ? rawImageMode : "off";
    setImageEnabled(imageMode !== "off");
    setImageSendMode(imageMode === "image_only" ? "image_only" : "with_greeting");
    setImageFile(asString(send.image_file, ""));
    // 允许保留已上传图片但关闭发送（image_mode=off）；重新勾选后无需重传。
    resetImagePreview();
    // 预览加载属于 profile 回填的一部分：任何调用方都不会只拿到 imageFile
    // 却遗漏 trigger，避免预览永久为空而阻断启动。
    void hydrateImage(data);
    setRule({
      requiredKeywords: joinKeywords(required.keywords, rule.requiredKeywords),
      anyKeywords: joinKeywords(any.keywords, rule.anyKeywords),
      excludeKeywords: joinKeywords(exclude.keywords, rule.excludeKeywords),
      scope: asScope(required.scope || any.scope || exclude.scope, rule.scope),
      match: asMatchMode(required.match || any.match || exclude.match, rule.match),
      caseSensitive: asBool(required.case_sensitive, rule.caseSensitive),
    });
    setFilterPolicy(pageFilters.strict === true ? "strict" : "warning");
    setCityValues(joinKeywords(asRecord(pageFilters.city).values, cityValues));
    setEducationValues(joinKeywords(asRecord(pageFilters.education).values, educationValues));
    setBossActiveValues(joinKeywords(asRecord(pageFilters.boss_active).values, bossActiveValues));
  }

  function currentProfileData() {
    return buildProfileData({
      label,
      startUrl,
      rule,
      cityValues,
      educationValues,
      bossActiveValues,
      filterPolicy,
      mode,
      greetingPath,
      imageEnabled,
      imageSendMode,
      imageFile,
      delayMin,
      delayMax,
      maxSent,
      dailyLimit,
      stopOnCaptcha,
    });
  }

  async function saveConfig() {
    if (imageBusy || imageBusyRef.current) {
      setMessage(t("sendImage.uploading"));
      return;
    }
    if (profileLoading) {
      setMessage(t("sendImage.profileBusy"));
      return;
    }
    if (mode !== "scan" && imageEnabled && !imageFile) {
      setMessage(imageError || t("validation.imageMissing"));
      return;
    }
    setBusy(true);
    setMessage(null);
    beginProfileOp();
    try {
      if (!imageOnly) {
        await ipc.saveGreeting(greeting.trim(), greetingPath.trim() || "./greetings/default.txt");
      }
      const savedName = resolveProfileName(profileName);
      await ipc.saveProfile(savedName, currentProfileData());
      await refreshProfiles(savedName);
      setMessage(imageEnabled ? t("message.savedWithImage") : t("message.saved"));
    } catch (err) {
      setMessage(t("message.saveFailed", { error: String(err) }));
    } finally {
      endProfileOp();
      setBusy(false);
    }
  }

  function validateBeforeRun(): string | null {
    if (imageBusy || imageBusyRef.current) return t("sendImage.uploading");
    if (profileLoading || profileOpsRef.current > 0) return t("sendImage.profileBusy");
    if (mode !== "scan" && !usrName.trim()) return t("validation.userName");
    if (!profileName.trim()) return t("validation.profileName");
    if ((mode === "review" || mode === "auto") && !imageOnly && !greeting.trim()) return t("validation.greeting");
    if (mode === "auto" && !rule.anyKeywords.trim()) return t("validation.anyKeywords");
    if (mode !== "scan" && imageEnabled) {
      if (!imageFile) return imageError || t("validation.imageMissing");
      // 磁盘上的图片可能已被删除或替换；预览未就绪时不允许带着失效路径启动。
      if (!imagePreview) return imageError || t("sendImage.previewLoading");
    }
    return null;
  }

  async function startRun() {
    const error = validateBeforeRun();
    if (error) {
      setMessage(error);
      return;
    }
    setBusy(true);
    setMessage(null);
    beginProfileOp();
    try {
      const page = await ipc.getBrowserPageState();
      if (!page.has_tab) {
        setMessage(t("message.openBrowserFirst"));
        return;
      }
      if (mode !== "scan" && !imageOnly) {
        await ipc.saveGreeting(greeting.trim(), greetingPath.trim() || "./greetings/default.txt");
      }
      const runProfileName = resolveProfileName(profileName);
      await ipc.saveProfile(runProfileName, currentProfileData());
      clear();
      setRunning(true);
      const progressChannel = new Channel<ProgressEvent>((ev) => {
        const timestamp = ev.ts_local || formatLocalTime();
        const event = { ...ev, ts_local: timestamp };
        pushEvent(event);
        pushLog(eventLogLine(event, timestamp));
      });
      const logChannel = new Channel<string>((line) => pushLog(`${formatLocalTime()} ${line}`));
      const config: RunConfig = {
        usrName: usrName.trim(),
        label: label.trim(),
        dryRun,
        profile: runProfileName,
        useCurrentPage: true,
      };
      await ipc.startRun(config, progressChannel, logChannel);
    } catch (err) {
      setRunning(false);
      pushLog(`${formatLocalTime()} ${t("message.startFailed", { error: String(err) })}`);
      setMessage(t("message.startFailed", { error: String(err) }));
    } finally {
      endProfileOp();
      setBusy(false);
    }
  }

  async function stopRun() {
    setBusy(true);
    try {
      await ipc.stopRun();
    } catch (err) {
      pushLog(`${formatLocalTime()} ${t("message.stopFailed", { error: String(err) })}`);
    } finally {
      setBusy(false);
    }
  }

  async function resetBrowser() {
    setBusy(true);
    try {
      await ipc.shutdownBrowser();
      setBrowserStatus(null);
      pushLog(`${formatLocalTime()} ${t("message.browserClosed")}`);
    } catch (err) {
      pushLog(`${formatLocalTime()} ${t("message.browserCloseFailed", { error: String(err) })}`);
    } finally {
      setBusy(false);
    }
  }

  async function openManualBrowser() {
    setBusy(true);
    setBrowserStatus(null);
    try {
      const state = await ipc.openManualBrowser(browser);
      const detail = t("message.manualBrowserOpened", { browser: t(`browser.${state.browser}`) });
      pushLog(`${formatLocalTime()} ${detail} ${state.url || ""}`.trim());
      setBrowserStatus(detail);
    } catch (err) {
      pushLog(`${formatLocalTime()} ${t("message.manualBrowserOpenFailed", { error: String(err) })}`);
      setBrowserStatus(t("message.manualBrowserOpenFailed", { error: String(err) }));
    } finally {
      setBusy(false);
    }
  }

  async function copyLogs() {
    try {
      await navigator.clipboard.writeText(logs.join("\n"));
      setMessage(t("message.logsCopied"));
    } catch {
      setMessage(t("message.logsCopyFailed"));
    }
  }

  function openImagePicker() {
    if (imageUploadDisabled || imageBusyRef.current || profileOpsRef.current > 0) return;
    const input = imageInputRef.current;
    if (!input) return;
    input.value = "";
    input.click();
  }

  async function handleImageFile(file: File | undefined) {
    if (!file) return;
    if (
      running ||
      imageBusy ||
      busy ||
      profileLoading ||
      imageBusyRef.current ||
      profileOpsRef.current > 0
    ) {
      if (profileLoading || profileOpsRef.current > 0) {
        setImageError(t("sendImage.profileBusy"));
      }
      return;
    }
    const extensionOk = /\.(png|jpe?g|gif)$/i.test(file.name);
    const typeOk = ["image/png", "image/jpeg", "image/gif"].includes(file.type);
    if (!extensionOk && !typeOk) {
      setImageError(t("sendImage.error.format"));
      return;
    }
    if (file.size > MAX_SEND_IMAGE_BYTES) {
      setImageError(t("sendImage.error.size"));
      return;
    }
    // 与 saveConfig 的 savedName 保持同一规则，避免图片写到另一个 profile 目录。
    const profile = imageTargetProfile;
    const token = imageLoadTokenRef.current + 1;
    imageLoadTokenRef.current = token;
    const uploadToken = imageUploadTokenRef.current + 1;
    imageUploadTokenRef.current = uploadToken;
    imageBusyRef.current = true;
    setImageBusy(true);
    setImageError(null);
    try {
      let dataUrl = "";
      let base64 = "";
      try {
        dataUrl = await readFileAsDataUrl(file);
        const marker = "base64,";
        const markerIndex = dataUrl.indexOf(marker);
        base64 = markerIndex >= 0 ? dataUrl.slice(markerIndex + marker.length) : "";
        if (!dataUrl.startsWith("data:image/") || !base64) {
          throw new Error("图片数据格式无效");
        }
      } catch {
        if (imageLoadTokenRef.current === token) {
          setImageError(t("sendImage.error.read"));
        }
        return;
      }
      if (imageLoadTokenRef.current !== token) return;
      let saved: SendImageInfo;
      try {
        saved = await ipc.saveSendImage(profile, file.name, base64);
      } catch (err) {
        if (imageLoadTokenRef.current === token) {
          setImageError(t("sendImage.error.saveFailed", { error: String(err) }));
        }
        return;
      }
      // 若上传期间预览代次意外失效，不把旧结果写回当前表单。
      if (imageLoadTokenRef.current !== token) return;
      // 文件已落盘后立即同步 imageFile；预览生成失败不能把保存结果判为失败。
      setImageFile(saved.path);
      setImageError(null);
      let dimensions = { width: 0, height: 0 };
      try {
        dimensions = await loadImageDimensions(dataUrl);
      } catch {
        dimensions = { width: 0, height: 0 };
      }
      if (imageLoadTokenRef.current !== token) return;
      setImagePreview({
        path: saved.path,
        name: saved.name,
        size: saved.size,
        format: saved.format,
        dataUrl,
        width: dimensions.width,
        height: dimensions.height,
      });
    } finally {
      // busy 按上传代次释放：旧上传结束不能清掉新上传（或切换 profile 后
      // 新发起上传）的忙碌态。
      if (imageUploadTokenRef.current === uploadToken) {
        imageBusyRef.current = false;
        setImageBusy(false);
      }
    }
  }

  function removeImage() {
    if (imageUploadDisabled || imageBusyRef.current || profileOpsRef.current > 0) return;
    resetImagePreview();
    // 这里只解除当前 profile 对图片的引用；旧文件会在下次上传时被清理。
    setImageFile("");
  }

  function handleImageDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setImageDragging(false);
    void handleImageFile(event.dataTransfer.files?.[0]);
  }

  async function submitReviewDecision(decision: "send" | "skip" | "quit") {
    setBusy(true);
    setMessage(null);
    try {
      await ipc.submitReviewDecision(decision);
      setMessage(
        decision === "send" ? t("message.reviewSend") : decision === "skip" ? t("message.reviewSkip") : t("message.reviewQuit"),
      );
    } catch (err) {
      setMessage(t("message.reviewSubmitFailed", { error: String(err) }));
    } finally {
      setBusy(false);
    }
  }

  let imageStatusMessage = "";
  if (imageBusy) imageStatusMessage = t("sendImage.uploading");
  else if (imageError) imageStatusMessage = imageError;
  else if (profileLoading) imageStatusMessage = t("sendImage.profileBusy");
  else if (imageEnabled && !imageFile) imageStatusMessage = t("sendImage.needUploadHint");

  return (
    <div className="min-h-screen bg-[var(--paper)] text-[var(--ink)]">
      <header className="border-b border-[var(--grid)] bg-[var(--panel)]">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-3 px-6 py-4">
          <div>
            <h1 className="text-xl font-semibold tracking-wide">Bosszhipin Job Bot</h1>
            <p className="mt-1 text-xs text-[var(--muted-fg)]">{t("appSubtitle")}</p>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
            <UpdateControls updater={updater} />
            <select
              value={lang}
              onChange={(event) => {
                const next = event.target.value as Lang;
                setLang(next);
              }}
              className="field-select w-28"
              aria-label={t("a11y.language")}
            >
              {LANGS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
            <span className={running ? "status-on" : "status-idle"}>{statusText}</span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-5">
        <UpdateNotices updater={updater} />
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(360px,0.85fr)]">
        <section className="space-y-5">
          <Panel title={t("panel.browserSetup")}>
            <p className="mb-3 text-sm text-[var(--ink)]">{t("browser.guide")}</p>
            <div className="flex flex-wrap items-end gap-3">
              <Field label={t("field.browser")}>
                <select className="field-select" value={browser} disabled={running || busy}
                  onChange={(e) => {
                    setBrowser(e.target.value as BrowserChoice);
                    setBrowserStatus(null);
                  }}>
                  <option value="auto">{t("browser.auto")}</option>
                  {/Windows|Macintosh/i.test(navigator.userAgent) && <option value="edge">{t("browser.edge")}</option>}
                  <option value="chrome">{t("browser.chrome")}</option>
                </select>
              </Field>
              <button className="btn-secondary" onClick={openManualBrowser} disabled={running || busy}>{t("button.openManualBrowser")}</button>
              <button className="btn-ghost" onClick={resetBrowser} disabled={running || busy}>{t("button.resetBrowser")}</button>
            </div>
            {browserStatus && <p className="message-line mt-2" role="status">{browserStatus}</p>}
          </Panel>
          <Panel title={t("panel.profile")}>
            <div className="grid gap-4 md:grid-cols-[1fr_1fr]">
              <Field label={t("field.currentProfile")}>
                <select
                  className="field-select"
                  value={profileName}
                  disabled={profileControlsDisabled}
                  title={
                    imageBusy
                      ? t("sendImage.switchBlocked")
                      : profileLoading
                        ? t("sendImage.profileBusy")
                        : undefined
                  }
                  onChange={(event) => {
                    const next = event.target.value;
                    setProfileName(next);
                    loadProfile(next);
                  }}
                >
                  {profiles.map((item) => (
                    <option key={item.name} value={item.name}>
                      {item.name}
                    </option>
                  ))}
                  {!profiles.some((item) => item.name === profileName) && (
                    <option value={profileName}>{profileName}</option>
                  )}
                </select>
              </Field>
              <Field label={t("field.profileName")}>
                <input
                  className="field-input"
                  value={profileName}
                  disabled={profileControlsDisabled}
                  title={
                    imageBusy
                      ? t("sendImage.switchBlocked")
                      : profileLoading
                        ? t("sendImage.profileBusy")
                        : undefined
                  }
                  onChange={(e) => setProfileName(e.target.value)}
                  placeholder="gui-default"
                />
              </Field>
            </div>
          </Panel>

          <Panel title={t("panel.mode")}>
            <div className="grid gap-3 sm:grid-cols-3">
              <ModeButton active={mode === "scan"} title={t("mode.scan.title")} desc={t("mode.scan.desc")} onClick={() => setMode("scan")} />
              <ModeButton active={mode === "review"} title={t("mode.review.title")} desc={t("mode.review.desc")} onClick={() => setMode("review")} />
              <ModeButton active={mode === "auto"} title={t("mode.auto.title")} desc={t("mode.auto.desc")} onClick={() => setMode("auto")} />
            </div>
            {mode === "auto" && (
              <div className="risk-box">
                {t("warning.auto")}
              </div>
            )}
          </Panel>

          <Panel title={t("panel.basic")}>
            <div className="grid gap-4 md:grid-cols-3">
              <Field label={t("field.userName")}>
                <input className="field-input" value={usrName} onChange={(e) => setUsrName(e.target.value)} placeholder={t("placeholder.userName")} />
              </Field>
              <Field label={t("field.searchKeyword")}>
                <input className="field-input" value={label} onChange={(e) => setLabel(e.target.value)} placeholder={t("placeholder.searchKeyword")} />
              </Field>
              <Field label={t("field.startUrl")}>
                <input className="field-input" value={startUrl} onChange={(e) => setStartUrl(e.target.value)} placeholder={t("placeholder.startUrl")} />
              </Field>
            </div>
          </Panel>

          <Panel title={t("panel.rules")}>
            <div className="grid gap-4 md:grid-cols-2">
              <Field label={t("field.requiredKeywords")}>
                <input className="field-input" value={rule.requiredKeywords} onChange={(e) => setRule({ ...rule, requiredKeywords: e.target.value })} placeholder={t("placeholder.requiredKeywords")} />
              </Field>
              <Field label={t("field.anyKeywords")}>
                <input className="field-input" value={rule.anyKeywords} onChange={(e) => setRule({ ...rule, anyKeywords: e.target.value })} placeholder={t("placeholder.anyKeywords")} />
              </Field>
              <Field label={t("field.excludeKeywords")}>
                <input className="field-input" value={rule.excludeKeywords} onChange={(e) => setRule({ ...rule, excludeKeywords: e.target.value })} placeholder={t("placeholder.excludeKeywords")} />
              </Field>
              <Field label={t("field.scope")}>
                <select className="field-select" value={rule.scope} onChange={(e) => setRule({ ...rule, scope: e.target.value as Scope })}>
                  <option value="title">{optionLabel(lang, "scope.title")}</option>
                  <option value="description">{optionLabel(lang, "scope.description")}</option>
                  <option value="title_description">{optionLabel(lang, "scope.title_description")}</option>
                  <option value="location">{optionLabel(lang, "scope.location")}</option>
                  <option value="all">{optionLabel(lang, "scope.all")}</option>
                </select>
              </Field>
              <Field label={t("field.match")}>
                <select className="field-select" value={rule.match} onChange={(e) => setRule({ ...rule, match: e.target.value as MatchMode })}>
                  <option value="contains">{optionLabel(lang, "match.contains")}</option>
                  <option value="regex">{optionLabel(lang, "match.regex")}</option>
                  <option value="exact">{optionLabel(lang, "match.exact")}</option>
                </select>
              </Field>
              <label className="checkbox-line self-end pb-2">
                <input type="checkbox" checked={rule.caseSensitive} onChange={(e) => setRule({ ...rule, caseSensitive: e.target.checked })} />
                <span>{t("field.caseSensitive")}</span>
              </label>
            </div>
          </Panel>

          <Panel title={t("panel.pageFilters")}>
            <div className="grid gap-4 md:grid-cols-2">
              <Field label={t("field.city")}>
                <OptionPicker
                  value={cityValues}
                  options={CITY_OPTIONS}
                  onChange={setCityValues}
                />
                <input className="field-input" value={cityValues} onChange={(e) => setCityValues(e.target.value)} placeholder={t("placeholder.city")} />
              </Field>
              <Field label={t("field.education")}>
                <OptionPicker
                  value={educationValues}
                  options={EDUCATION_OPTIONS}
                  onChange={setEducationValues}
                />
                <input className="field-input" value={educationValues} onChange={(e) => setEducationValues(e.target.value)} placeholder={t("placeholder.education")} />
              </Field>
              <Field label={t("field.bossActive")}>
                <OptionPicker
                  value={bossActiveValues}
                  options={BOSS_ACTIVE_OPTIONS}
                  onChange={setBossActiveValues}
                />
                <input className="field-input" value={bossActiveValues} onChange={(e) => setBossActiveValues(e.target.value)} placeholder={t("placeholder.bossActive")} />
              </Field>
              <Field label={t("field.filterPolicy")}>
                <select className="field-select" value={filterPolicy} onChange={(e) => setFilterPolicy(e.target.value as FilterPolicy)}>
                  <option value="warning">{t("filter.warning")}</option>
                  <option value="strict">{t("filter.strict")}</option>
                </select>
              </Field>
            </div>
          </Panel>

          <Panel title={t("panel.greeting")}>
            <Field label={t("field.greetingFile")}>
              <input
                className="field-input"
                value={greetingPath}
                onChange={(e) => setGreetingPath(e.target.value)}
                placeholder="./greetings/default.txt"
                disabled={greetingSkipped}
              />
            </Field>
            <textarea
              className={`field-textarea mt-4 min-h-40${greetingSkipped ? " send-image-muted-input" : ""}`}
              value={greeting}
              onChange={(e) => setGreeting(e.target.value)}
              placeholder={t("placeholder.greeting")}
              disabled={greetingSkipped}
            />
            {greetingSkipped && <p className="send-image-note">{t("sendImage.greetingSkipNote")}</p>}
          </Panel>

          <Panel title={t("panel.sendImage")}>
            <input
              ref={imageInputRef}
              type="file"
              accept=".png,.jpg,.jpeg,.gif,image/png,image/jpeg,image/gif"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                void handleImageFile(file);
              }}
            />
            <div
              className={imageDragging ? "send-image-drop is-dragging" : "send-image-drop"}
              onDragOver={(e) => {
                e.preventDefault();
                if (
                  !imageUploadDisabled &&
                  Array.from(e.dataTransfer.types).includes("Files")
                ) {
                  setImageDragging(true);
                }
              }}
              onDragLeave={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const outside =
                  e.clientX <= rect.left ||
                  e.clientX >= rect.right ||
                  e.clientY <= rect.top ||
                  e.clientY >= rect.bottom;
                if (outside) setImageDragging(false);
              }}
              onDrop={handleImageDrop}
            >
              {imagePreview ? (
                <div className="send-image-card">
                  <button
                    type="button"
                    className="send-image-thumb-btn"
                    onClick={openImagePicker}
                    disabled={imageUploadDisabled}
                    aria-label={t("sendImage.replace")}
                  >
                    <img src={imagePreview.dataUrl} alt={imagePreview.name} />
                    <span className="send-image-tag">{t("sendImage.uploadedTag")}</span>
                  </button>
                  <div className="send-image-meta">
                    <div className="send-image-name">{imagePreview.name}</div>
                    <div className="send-image-spec">{imageMeta(imagePreview)}</div>
                    <div className="send-image-actions">
                      <button
                        type="button"
                        className="send-image-mini-btn"
                        onClick={openImagePicker}
                        disabled={imageUploadDisabled}
                      >
                        {t("sendImage.replace")}
                      </button>
                      <button
                        type="button"
                        className="send-image-mini-btn danger"
                        onClick={removeImage}
                        disabled={imageUploadDisabled}
                      >
                        {t("sendImage.remove")}
                      </button>
                    </div>
                    <p className="send-image-hint">{t("sendImage.keepHint")}</p>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  className="send-image-upload"
                  onClick={openImagePicker}
                  disabled={imageUploadDisabled}
                >
                  <span className="send-image-upload-glyph" aria-hidden="true">↑</span>
                  <span>
                    <span className="send-image-upload-title">{t("sendImage.uploadTitle")}</span>
                    <span className="send-image-upload-help">{t("sendImage.uploadHelp")}</span>
                    <span className="send-image-upload-spec">{t("sendImage.formats")}</span>
                  </span>
                </button>
              )}
            </div>
            {imageStatusMessage && (
              <p
                className={imageError ? "send-image-error" : "send-image-note"}
                role="status"
                aria-live="polite"
              >
                {imageStatusMessage}
              </p>
            )}
            <div className="send-image-inline">
              <label className="checkbox-line">
                <input
                  type="checkbox"
                  checked={imageEnabled}
                  disabled={imageUploadDisabled}
                  onChange={(e) => {
                    setImageEnabled(e.target.checked);
                  }}
                />
                <span>{t("sendImage.enable")}</span>
              </label>
              <span className="text-xs text-[var(--muted-fg)]">{t("sendImage.enableHint")}</span>
            </div>
            <fieldset
              className={`send-image-modes${imageModesDisabled ? " is-disabled" : ""}`}
              disabled={imageModesDisabled}
            >
              <legend className="send-image-sr-only">{t("sendImage.modeLegend")}</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                <label
                  className={`mode-button send-image-mode${
                    imageEnabled && imageSendMode === "with_greeting" ? " active" : ""
                  }${imageModesDisabled ? " is-disabled" : ""}`}
                >
                  <input
                    type="radio"
                    name="image-send-mode"
                    value="with_greeting"
                    checked={imageSendMode === "with_greeting"}
                    onChange={() => setImageSendMode("with_greeting")}
                  />
                  <span className="send-image-mode-text">
                    <strong>{t("sendImage.afterGreeting")}</strong>
                    <small>{t("sendImage.afterGreetingDesc")}</small>
                  </span>
                </label>
                <label
                  className={`mode-button send-image-mode${
                    imageEnabled && imageSendMode === "image_only" ? " active" : ""
                  }${imageModesDisabled ? " is-disabled" : ""}`}
                >
                  <input
                    type="radio"
                    name="image-send-mode"
                    value="image_only"
                    checked={imageSendMode === "image_only"}
                    onChange={() => setImageSendMode("image_only")}
                  />
                  <span className="send-image-mode-text">
                    <strong>{t("sendImage.imageOnly")}</strong>
                    <small>{t("sendImage.imageOnlyDesc")}</small>
                  </span>
                </label>
              </div>
            </fieldset>
            {mode === "scan" && <p className="send-image-note">{t("sendImage.scanNote")}</p>}
            <div className="send-image-notes">
              <span>{t("sendImage.rules.oneImage")}</span>
              <span>{t("sendImage.rules.quota")}</span>
              <span>{t("sendImage.rules.local")}</span>
              <span>{t("sendImage.profileTargetHint", { name: imageTargetProfile })}</span>
            </div>
          </Panel>

          <Panel title={t("panel.sendPolicy")}>
            <div className="grid gap-4 md:grid-cols-4">
              <Field label={t("field.delayMin")}>
                <input className="field-input" value={delayMin} onChange={(e) => setDelayMin(e.target.value)} inputMode="decimal" />
              </Field>
              <Field label={t("field.delayMax")}>
                <input className="field-input" value={delayMax} onChange={(e) => setDelayMax(e.target.value)} inputMode="decimal" />
              </Field>
              <Field label={t("field.maxSent")}>
                <input className="field-input" value={maxSent} onChange={(e) => setMaxSent(e.target.value)} inputMode="numeric" />
              </Field>
              <Field label={t("field.dailyLimit")}>
                <input className="field-input" value={dailyLimit} onChange={(e) => setDailyLimit(e.target.value)} inputMode="numeric" />
              </Field>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-4">
              <label className="checkbox-line">
                <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
                <span>{t("toggle.dryRun")}</span>
              </label>
              <label className="checkbox-line">
                <input type="checkbox" checked={stopOnCaptcha} onChange={(e) => setStopOnCaptcha(e.target.checked)} />
                <span>{t("toggle.stopCaptcha")}</span>
              </label>
            </div>
          </Panel>

          <div className="flex flex-wrap items-center gap-3">
            <button className="btn-primary" onClick={startRun} disabled={running || busy || imageBusy || profileLoading}>{t("button.start")}</button>
            <button className="btn-secondary" onClick={stopRun} disabled={!running || busy}>{t("button.stop")}</button>
            <button className="btn-secondary" onClick={saveConfig} disabled={busy || imageBusy || profileLoading}>{t("button.saveProfile")}</button>
            {message && <span className="message-line">{message}</span>}
          </div>
        </section>

        <aside className="space-y-5">
          {reviewPending && (
            <Panel title={t("panel.review")}>
              <ReviewCard
                pending={reviewPending}
                busy={busy}
                onDecision={submitReviewDecision}
                t={t}
                imagePreview={imagePreview}
              />
            </Panel>
          )}

          <Panel title={t("panel.run")}>
            <div className="stat-grid">
              <Stat label={t("stat.browser")} value={running ? t("status.running") : t("status.idle")} />
              <Stat label={t("stat.scanned")} value={stats.scanned} />
              <Stat label={t("stat.sent")} value={stats.sent} />
              <Stat label={t("stat.skipped")} value={stats.skipped} />
            </div>
            <div className="mt-4 space-y-3 text-sm">
              <InfoLine label={t("info.currentJob")} value={formatJobLine(currentJob)} />
              <InfoLine label={t("info.requestUrl")} value={asString(pageState?.requested_url, "-")} />
              <InfoLine label={t("info.actualUrl")} value={asString(pageState?.actual_url, "-")} />
              <InfoLine label={t("info.urlStatus")} value={pageState?.redirected ? t("url.redirected") : t("url.notRedirected")} />
              <InfoLine label={t("info.matchReason")} value={asString(currentJob?.match_reason || currentJob?.reason || latestSent?.match_explanation || latestSkip?.detail, "-")} />
              <InfoLine label={t("info.skipReason")} value={asString(latestSkip?.detail || latestSkip?.reason, "-")} />
              <InfoLine label={t("info.sendStatus")} value={asString(latestSent?.status, "-")} />
            </div>
            <div className="mt-4 space-y-2 text-sm">
              <span className="field-label">{t("info.pageFilterResult")}</span>
              {pageFilterStates.length === 0 ? (
                <p className="empty-text">{t("empty.pageFilters")}</p>
              ) : (
                pageFilterStates.map((item, index) => (
                  <div key={index} className={item.status === "failed" ? "event-row error" : "event-row"}>
                    <span className="event-kind">{asString(item.status, "-")}</span>
                    <span className="event-payload">{asString(item.message, "-")}</span>
                  </div>
                ))
              )}
            </div>
          </Panel>

          <Panel title={t("panel.events")}>
            <div className="event-list">
              {events.length === 0 ? (
                <p className="empty-text">{t("empty.events")}</p>
              ) : (
                events.slice(-80).map((event, index) => <EventRow key={`${event.kind}-${index}`} event={event} />)
              )}
            </div>
          </Panel>
          <Panel title={t("panel.logs")}>
            <pre ref={logRef} className="log-box">{logs.length ? logs.join("\n") : t("empty.logs")}</pre>
            <div className="mt-3 flex flex-wrap gap-3">
              <button className="btn-secondary" onClick={copyLogs}>{t("button.copyLogs")}</button>
            </div>
          </Panel>
        </aside>
        </div>
      </main>
      <UpdateDialog updater={updater} />
    </div>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="panel">
      <div className="panel-title">{title}</div>
      {children}
    </section>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="field-label">{label}</span>
      {children}
    </label>
  );
}

function ModeButton({ active, title, desc, onClick }: { active: boolean; title: string; desc: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={active ? "mode-button active" : "mode-button"}>
      <span className="block text-sm font-semibold">{title}</span>
      <span className="mt-1 block text-xs text-[var(--muted-fg)]">{desc}</span>
    </button>
  );
}

function OptionPicker({
  value,
  options,
  onChange,
}: {
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  const selected = value
    .split(/[,，\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
  return (
    <div className="option-picker">
      {options.map((option) => (
        <button
          type="button"
          key={option}
          className={selected.includes(option) ? "option-chip active" : "option-chip"}
          onClick={() => onChange(toggleCsvValue(value, option))}
        >
          {option}
        </button>
      ))}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="stat-cell">
      <span className="field-label">{label}</span>
      <span className="text-lg font-semibold text-[var(--signal)]">{value}</span>
    </div>
  );
}

function InfoLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid grid-cols-[84px_minmax(0,1fr)] gap-2 border-b border-[var(--grid)] pb-2">
      <span className="text-xs text-[var(--muted-fg)]">{label}</span>
      <span className="break-words text-[var(--ink)]">{value}</span>
    </div>
  );
}

function EventRow({ event }: { event: ProgressEvent }) {
  const display = formatEventForDisplay(event, formatLocalTime());
  return (
    <div className={`event-row ${display.severity}`}>
      <div className="event-meta">
        <span className="event-time">{display.time || "-"}</span>
        <span className="event-title">{display.title}</span>
      </div>
      <div className="event-body">
        <span className="event-summary">{display.summary}</span>
        {display.details && <span className="event-details">{display.details}</span>}
      </div>
    </div>
  );
}

function ReviewCard({
  pending,
  busy,
  onDecision,
  t,
  imagePreview,
}: {
  pending: Record<string, unknown>;
  busy: boolean;
  onDecision: (decision: "send" | "skip" | "quit") => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
  imagePreview: ImagePreview | null;
}) {
  const job = asRecord(pending.job);
  const details = asRecord(pending.details);
  const imageMode = asString(pending.image_mode, "off");
  const imageFile = asString(pending.image_file, "");
  const sendsImage =
    (imageMode === "with_greeting" || imageMode === "image_only") && Boolean(imageFile);
  // 审核事件与图片预览都以文件名为准（后端 payload 取 Path.name）。
  const preview = sendsImage && imagePreview && imagePreview.name === imageFile ? imagePreview : null;
  return (
    <div className="space-y-3">
      <div className="review-title">{formatJobLine(job)}</div>
      <InfoLine label={t("review.matchInfo")} value={asString(details.reason, "-")} />
      <InfoLine label={t("review.jobDetail")} value={asString(pending.job_description, "-")} />
      {imageMode !== "image_only" && (
        <div>
          <span className="field-label">{t("review.greeting")}</span>
          <pre className="review-greeting">{asString(pending.greeting, "")}</pre>
        </div>
      )}
      {sendsImage && (
        <div>
          <span className="field-label">
            {t(imageMode === "image_only" ? "sendImage.review.imageOnlyLabel" : "sendImage.review.imageLabel")}
          </span>
          {preview ? (
            <div className="send-image-review">
              <img src={preview.dataUrl} alt={preview.name} />
              <div className="send-image-review-meta">
                <strong>{preview.name}</strong>
                <span>{imageMeta(preview)}</span>
              </div>
            </div>
          ) : (
            <div className="send-image-review-note">
              {t("sendImage.review.previewUnavailable", { name: imageFile || "-" })}
            </div>
          )}
        </div>
      )}
      <div className="grid grid-cols-3 gap-2">
        <button className="btn-primary" onClick={() => onDecision("send")} disabled={busy}>{t("button.send")}</button>
        <button className="btn-secondary" onClick={() => onDecision("skip")} disabled={busy}>{t("button.skip")}</button>
        <button className="btn-ghost" onClick={() => onDecision("quit")} disabled={busy}>{t("button.stop")}</button>
      </div>
    </div>
  );
}

function joinKeywords(value: unknown, fallback: string) {
  return Array.isArray(value) ? value.map(String).join(",") : fallback;
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function asString(value: unknown, fallback: string) {
  if (value === undefined || value === null || value === "") return fallback;
  return String(value);
}

function asBool(value: unknown, fallback: boolean) {
  return typeof value === "boolean" ? value : fallback;
}

function asMode(value: unknown, fallback: Mode): Mode {
  return value === "scan" || value === "review" || value === "auto" ? value : fallback;
}

function asScope(value: unknown, fallback: Scope): Scope {
  return value === "title" || value === "description" || value === "title_description" || value === "location" || value === "all" ? value : fallback;
}

function asMatchMode(value: unknown, fallback: MatchMode): MatchMode {
  return value === "contains" || value === "regex" || value === "exact" ? value : fallback;
}

function latestPayload(events: ProgressEvent[], kind: ProgressEvent["kind"]) {
  return [...events].reverse().find((event) => event.kind === kind)?.payload;
}

function latestJob(events: ProgressEvent[]) {
  return [...events].reverse().find((event) => event.kind === "job_found")?.payload;
}

function summarizeEvents(events: ProgressEvent[]) {
  return events.reduce(
    (acc, event) => {
      if (event.kind === "job_found") acc.scanned += 1;
      if (event.kind === "job_skipped") acc.skipped += 1;
      if (event.kind === "letter_sent" && event.payload.status === "sent") acc.sent += 1;
      return acc;
    },
    { scanned: 0, skipped: 0, sent: 0 },
  );
}

function formatJobLine(payload: Record<string, unknown> | undefined) {
  if (!payload) return "-";
  const title = asString(payload.title, "");
  const company = asString(payload.company, "");
  const location = asString(payload.location, "");
  return [title, company, location].filter(Boolean).join(" / ") || "-";
}

function toRepoRelativePath(path: string) {
  return path.replace(/\\/g, "/").replace(/^.*?\/greetings\//, "./greetings/");
}

function formatLocalTime() {
  const date = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
